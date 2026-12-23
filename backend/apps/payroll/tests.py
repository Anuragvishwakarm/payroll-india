from datetime import date
from decimal import Decimal

from django.core.management import call_command
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import MonthlyAttendance
from apps.employees.models import Employee
from apps.organizations.models import Branch, Company
from apps.salary.models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine

from .engine import PayrollError, calculate_employee
from .models import PayrollRun
from .services import approve_run, calculate_run

Cat = SalaryComponent.Category
Calc = StructureLine.CalcType
D = Decimal


class PayrollTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_statutory_rules')
        cls.company = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        cls.branch = Branch.objects.create(company=cls.company, name='Mumbai', state='Maharashtra')
        cls.month = date(2026, 12, 1)
        cls.hr = User.objects.create_user('hr', password='x', company=cls.company, role=User.Role.HR)
        cls.fin = User.objects.create_user('fin', password='x', company=cls.company, role=User.Role.FINANCE)
        cls.emp_user = User.objects.create_user('emp', password='x', company=cls.company,
                                                role=User.Role.EMPLOYEE)
        cls.structure = SalaryStructure.objects.create(company=cls.company, name='Std')
        for code, cat, calc, value in [('BASIC', Cat.BASIC, Calc.PERCENT_OF_CTC, 50),
                                       ('HRA', Cat.HRA, Calc.PERCENT_OF_BASIC, 40),
                                       ('CONV', Cat.ALLOWANCE, Calc.FIXED, 1600),
                                       ('SPL', Cat.ALLOWANCE, Calc.BALANCE, 0)]:
            comp = SalaryComponent.objects.create(company=cls.company, code=code, name=code, category=cat)
            StructureLine.objects.create(company=cls.company, structure=cls.structure, component=comp,
                                         calc_type=calc, value=value)

    @classmethod
    def make_employee(cls, code, gender, ctc, user=None, joined=date(2025, 1, 1), lop=0):
        employee = Employee.objects.create(
            company=cls.company, branch=cls.branch, employee_code=code, first_name=code, gender=gender,
            date_of_birth=date(1990, 1, 1), date_of_joining=joined, user=user)
        EmployeeSalary.objects.create(company=cls.company, employee=employee, structure=cls.structure,
                                      annual_ctc=ctc, effective_from=date(2025, 1, 1))
        if lop is not None:
            MonthlyAttendance.objects.create(company=cls.company, employee=employee, month=cls.month,
                                             lop_days=lop)
        return employee

    def calc(self, employee, covered=False):
        attendance = MonthlyAttendance.objects.filter(employee=employee, month=self.month).first()
        revisions = list(EmployeeSalary.objects.filter(employee=employee).select_related('structure'))
        return calculate_employee(employee, self.month, attendance, revisions, covered)

    @staticmethod
    def amount(result, code):
        return next(l.amount for l in result.lines if l.code == code)

    def test_standard_salary_deductions(self):
        r = self.calc(self.make_employee('E1', 'F', 600000))
        self.assertEqual(r.gross_earnings, D('50000.00'))
        self.assertEqual(self.amount(r, 'PF'), D('1800'))          # 12% of the 15,000 ceiling
        self.assertEqual(self.amount(r, 'PT'), D('200'))
        self.assertNotIn('ESI', [l.code for l in r.lines])         # gross is above 21,000
        self.assertEqual(r.net_pay, D('48000.00'))
        self.assertEqual(r.employer_contributions, D('1950'))      # 550 + 1250 + 75 + 75

    def test_low_salary_gets_esi(self):
        r = self.calc(self.make_employee('E2', 'M', 240000))
        self.assertEqual(r.gross_earnings, D('20000.00'))
        self.assertEqual(self.amount(r, 'PF'), D('1200'))
        self.assertEqual(self.amount(r, 'ESI'), D('150'))
        self.assertEqual(self.amount(r, 'ESI_ER'), D('650'))
        self.assertEqual(self.amount(r, 'PT'), D('200'))
        self.assertEqual(r.net_pay, D('18450.00'))

    def test_loss_of_pay_is_prorated_by_calendar_days(self):
        r = self.calc(self.make_employee('E3', 'F', 600000, lop=2))
        self.assertEqual(r.paid_days, D('29'))
        self.assertEqual(r.gross_earnings, D('46774.19'))          # 50,000 x 29/31

    def test_mid_month_joiner_is_paid_only_from_joining_date(self):
        r = self.calc(self.make_employee('E4', 'M', 240000, joined=date(2026, 12, 16)))
        self.assertEqual(r.paid_days, D('16'))                     # 16 to 31 December

    def test_pf_on_full_wages_flag(self):
        emp = self.make_employee('E5', 'F', 600000)
        emp.pf_on_full_wages = True
        r = self.calc(emp)
        self.assertEqual(self.amount(r, 'PF'), D('3000'))          # 12% of 25,000
        self.assertEqual(self.amount(r, 'EPS_ER'), D('1250'))      # EPS stays capped

    def test_esi_continues_for_the_contribution_period(self):
        r = self.calc(self.make_employee('E6', 'F', 600000), covered=True)
        self.assertEqual(self.amount(r, 'ESI'), D('375'))

    def test_run_reports_missing_attendance_and_blocks_approval(self):
        self.make_employee('E1', 'F', 600000)
        self.make_employee('E7', 'M', 240000, lop=None)            # no attendance row
        run = calculate_run(PayrollRun.objects.create(company=self.company, month=self.month))
        self.assertEqual(run.payslips.count(), 1)
        self.assertEqual(run.issues[0]['employee_code'], 'E7')
        with self.assertRaises(PayrollError):
            approve_run(run, self.fin)

    def test_workflow_roles_stale_inputs_and_lock(self):
        asha = self.make_employee('E1', 'F', 600000)
        base = '/api/payroll/runs/'
        self.client.force_authenticate(self.hr)
        res = self.client.post(base, {'month': '2026-12-01'}, format='json')
        self.assertEqual(res.status_code, 201, res.content)
        run_id = res.json()['id']

        self.client.force_authenticate(self.fin)
        self.assertEqual(self.client.post(f'{base}{run_id}/calculate/').status_code, 403)
        self.client.force_authenticate(self.hr)
        res = self.client.post(f'{base}{run_id}/calculate/')
        self.assertEqual((res.status_code, res.json()['status'], res.json()['issues']), (200, 'calculated', []))
        self.assertEqual(self.client.post(f'{base}{run_id}/approve/').status_code, 403)

        attendance = MonthlyAttendance.objects.get(employee=asha)   # data changes after calculation
        attendance.lop_days = 1
        attendance.save()
        self.client.force_authenticate(self.fin)
        self.assertEqual(self.client.post(f'{base}{run_id}/approve/').status_code, 400)

        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.post(f'{base}{run_id}/calculate/').status_code, 200)
        self.client.force_authenticate(self.fin)
        res = self.client.post(f'{base}{run_id}/approve/')
        self.assertEqual((res.status_code, res.json()['status']), (200, 'approved'))

        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.post(f'{base}{run_id}/calculate/').status_code, 400)  # approved
        self.client.force_authenticate(self.fin)
        res = self.client.post(f'{base}{run_id}/lock/')
        self.assertEqual(res.json()['status'], 'locked')
        attendance.refresh_from_db()
        self.assertTrue(attendance.is_locked)

        self.client.force_authenticate(self.hr)
        res = self.client.post('/api/attendance/monthly/unlock/', {'month': '2026-12-01'}, format='json')
        self.assertEqual(res.status_code, 400)

    def test_employee_sees_own_payslip_only_after_approval(self):
        self.make_employee('E1', 'F', 600000, user=self.emp_user)
        self.make_employee('E2', 'M', 240000)
        run = calculate_run(PayrollRun.objects.create(company=self.company, month=self.month))
        self.client.force_authenticate(self.emp_user)
        self.assertEqual(self.client.get('/api/payroll/payslips/').json(), [])
        approve_run(run, self.fin)
        rows = self.client.get('/api/payroll/payslips/').json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(Decimal(rows[0]['net_pay']), D('48000.00'))