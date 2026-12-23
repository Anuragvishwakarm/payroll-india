from datetime import date
from decimal import Decimal
from unittest.mock import patch

from django.core.management import call_command
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import MonthlyAttendance
from apps.audit.models import AuditLog
from apps.employees.models import Employee
from apps.organizations.models import Branch, Company
from apps.payroll.models import PayrollRun
from apps.payroll.services import approve_run, calculate_run
from apps.salary.models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine

from .models import InvestmentDeclaration, TaxOpeningBalance

D = Decimal
Cat = SalaryComponent.Category
Calc = StructureLine.CalcType
NOV, DEC, JAN = date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1)
ME = '/api/me/'
HR_DECLARATIONS = '/api/tax/declarations/'


class SelfServiceBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_statutory_rules')
        cls.company = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        cls.branch = Branch.objects.create(company=cls.company, name='Mumbai', state='Maharashtra')
        make = User.objects.create_user
        cls.hr = make('hr', password='x', company=cls.company, role=User.Role.HR)
        cls.fin = make('fin', password='x', company=cls.company, role=User.Role.FINANCE)
        cls.user1 = make('emp1', password='x', company=cls.company, role=User.Role.EMPLOYEE)
        cls.user2 = make('emp2', password='x', company=cls.company, role=User.Role.EMPLOYEE)
        cls.loose = make('loose', password='x', company=cls.company, role=User.Role.EMPLOYEE)  # no employee record
        cls.structure = SalaryStructure.objects.create(company=cls.company, name='Std')
        for code, cat, calc_type, value in [('BASIC', Cat.BASIC, Calc.PERCENT_OF_CTC, 50),
                                            ('HRA', Cat.HRA, Calc.PERCENT_OF_BASIC, 40),
                                            ('CONV', Cat.ALLOWANCE, Calc.FIXED, 1600),
                                            ('SPL', Cat.ALLOWANCE, Calc.BALANCE, 0)]:
            comp = SalaryComponent.objects.create(company=cls.company, code=code, name=code, category=cat)
            StructureLine.objects.create(company=cls.company, structure=cls.structure, component=comp,
                                         calc_type=calc_type, value=value)
        cls.e1 = cls.make_employee('E1', 1500000, user=cls.user1)    # Rs 1,25,000 a month

    def setUp(self):
        patcher = patch('apps.taxation.self_service.current_tax_year', return_value=2026)
        patcher.start()
        self.addCleanup(patcher.stop)

    @classmethod
    def make_employee(cls, code, ctc, user=None):
        employee = Employee.objects.create(
            company=cls.company, branch=cls.branch, employee_code=code, first_name=code, gender='F',
            date_of_birth=date(1990, 1, 1), date_of_joining=date(2025, 1, 1), pan='ABCDE1234F', user=user)
        EmployeeSalary.objects.create(company=cls.company, employee=employee, structure=cls.structure,
                                      annual_ctc=ctc, effective_from=date(2025, 1, 1))
        return employee

    def attend(self, employee, *months):
        for month in months:
            MonthlyAttendance.objects.create(company=self.company, employee=employee, month=month, lop_days=0)

    def opening(self, employee, income, tds, through):
        return TaxOpeningBalance.objects.create(
            company=self.company, employee=employee, tax_year=2026, taxable_income=D(income),
            tds_deducted=D(tds), covers_through=through)

    def run_month(self, month):
        return calculate_run(PayrollRun.objects.create(company=self.company, month=month))

    @staticmethod
    def line(payslip, code):
        return payslip.lines.get(code=code).amount

    @staticmethod
    def rows(res):
        data = res.json()
        return data['results'] if isinstance(data, dict) else data

    def declare(self, user, category, amount):
        self.client.force_authenticate(user)
        res = self.client.post(f'{ME}declarations/', {'tax_year': 2026, 'category': category,
                                                      'declared_amount': amount}, format='json')
        self.assertEqual(res.status_code, 201, res.content)
        return res.json()['id']

    def decide(self, user, line_id, name, data=None):
        self.client.force_authenticate(user)
        return self.client.post(f'{HR_DECLARATIONS}{line_id}/{name}/', data or {}, format='json')


class DeclarationTests(SelfServiceBase):
    def test_employee_sees_and_edits_only_own_declarations(self):
        self.make_employee('E2', 600000, user=self.user2)
        url = f'{ME}declarations/'
        body = {'tax_year': 2026, 'category': '80C', 'declared_amount': '100000', 'remarks': 'ELSS'}
        self.client.force_authenticate(self.user1)
        # HR fields in the body are ignored: a new line is always pending
        res = self.client.post(url, body | {'status': 'verified', 'verified_amount': '100000'}, format='json')
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual((res.json()['status'], res.json()['verified_amount']), ('pending', None))
        mine = res.json()['id']
        self.assertEqual(InvestmentDeclaration.objects.get(pk=mine).employee, self.e1)
        # one line per category; current tax year only; known categories only
        self.assertEqual(self.client.post(url, body, format='json').status_code, 400)
        self.assertEqual(self.client.post(url, body | {'category': '80D', 'tax_year': 2025}, format='json').status_code, 400)
        self.assertEqual(self.client.post(url, body | {'category': 'ZZZ'}, format='json').status_code, 400)
        self.assertEqual(len(self.rows(self.client.get(url))), 1)
        # another employee cannot see or touch it
        self.client.force_authenticate(self.user2)
        self.assertEqual(self.rows(self.client.get(url)), [])
        self.assertEqual(self.client.get(f'{url}{mine}/').status_code, 404)
        self.assertEqual(self.client.patch(f'{url}{mine}/', {'declared_amount': '1'}, format='json').status_code, 404)
        # HR without an employee record and an unlinked employee user have no self-service
        for user in (self.hr, self.loose):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_hr_decisions_and_the_employee_edit_rule(self):
        line = self.declare(self.user1, '80C', '100000')
        mine = f'{ME}declarations/{line}/'
        self.assertEqual(self.decide(self.user1, line, 'verify').status_code, 403)
        self.assertEqual(self.decide(self.fin, line, 'verify').status_code, 403)
        self.assertEqual(self.decide(self.hr, line, 'verify', {'verified_amount': '100001'}).status_code, 400)
        res = self.decide(self.hr, line, 'verify', {'verified_amount': '80000', 'note': 'Receipt checked'})
        self.assertEqual(res.status_code, 200, res.content)
        self.assertEqual((res.json()['status'], D(res.json()['verified_amount']), res.json()['verifier_note']),
                         ('verified', D('80000'), 'Receipt checked'))
        # the employee sees the decision but cannot change a verified line
        self.client.force_authenticate(self.user1)
        self.assertEqual(self.client.patch(mine, {'declared_amount': '90000'}, format='json').status_code, 400)
        seen = self.client.get(mine).json()
        self.assertEqual((seen['status'], D(seen['verified_amount'])), ('verified', D('80000')))
        # HR reopens the line; the employee can edit it again and it stays pending
        self.assertEqual(self.decide(self.hr, line, 'unverify').status_code, 200)
        self.assertEqual(self.decide(self.hr, line, 'unverify').status_code, 400)   # already pending
        self.client.force_authenticate(self.user1)
        res = self.client.patch(mine, {'declared_amount': '90000'}, format='json')
        self.assertEqual((res.status_code, res.json()['status'], res.json()['verified_amount']), (200, 'pending', None))
        # rejecting needs a reason, and rejected means zero counted
        self.assertEqual(self.decide(self.hr, line, 'reject').status_code, 400)
        res = self.decide(self.hr, line, 'reject', {'note': 'Receipt unreadable'})
        self.assertEqual((res.json()['status'], D(res.json()['verified_amount'])), ('rejected', D('0')))
        # the employee corrects a rejected line and it goes back to HR
        self.client.force_authenticate(self.user1)
        res = self.client.patch(mine, {'declared_amount': '70000'}, format='json')
        self.assertEqual((res.status_code, res.json()['status'], res.json()['verified_amount']), (200, 'pending', None))
        # only the successful HR decisions are audited
        log = list(AuditLog.objects.filter(action__startswith='decl_').order_by('id'))
        self.assertEqual([entry.action for entry in log], ['decl_verified', 'decl_unverified', 'decl_rejected'])
        self.assertEqual((log[0].username, log[0].employee_code, log[0].detail), ('hr', 'E1', '80C 2026: verified 80000.00'))
        self.assertEqual(log[2].detail, '80C 2026: rejected 0.00')

    def test_tax_summary_and_deduction_categories(self):
        self.attend(self.e1, NOV)
        self.opening(self.e1, 875000, 35000, date(2026, 10, 1))
        approve_run(self.run_month(NOV), self.fin)
        self.declare(self.user1, '80C', '100000')
        data = self.client.get(f'{ME}tax-summary/').json()
        self.assertEqual(data['regime'], {'tax_year': 2026, 'regime': 'new', 'is_default': True, 'can_change': False})
        self.assertEqual((D(data['declared_total']), D(data['verified_total'])), (D('100000'), D('0')))
        # November: (97,500 annual tax - 35,000 already deducted) / 5 months left = 12,500
        self.assertEqual([m['month'] for m in data['months']], ['2026-11-01'])
        self.assertEqual(D(data['tds_deducted_so_far']), D('12500'))
        self.assertEqual(data['projected']['as_of_month'], '2026-11-01')
        self.assertEqual(D(data['projected']['annual_tax']), D('97500'))
        self.assertEqual(D(data['projected']['taxable_income_annual']), D('1425000'))   # 15,00,000 - 75,000
        self.assertEqual(D(data['opening']['taxable_income']), D('875000'))
        cats = {c['code']: c for c in self.client.get(f'{ME}deduction-categories/').json()}
        self.assertEqual((D(cats['80C']['annual_limit']), cats['80C']['allowed_old'], cats['80C']['allowed_new']),
                         (D('150000'), True, False))


class RegimeAndTdsTests(SelfServiceBase):
    def test_regime_can_change_until_the_first_approved_payslip(self):
        url = f'{ME}regime/'
        self.client.force_authenticate(self.user1)
        self.assertEqual(self.client.get(url).json(),
                         {'tax_year': 2026, 'regime': 'new', 'is_default': True, 'can_change': True})
        res = self.client.post(url, {'tax_year': 2026, 'regime': 'old'}, format='json')
        self.assertEqual((res.status_code, res.json()['regime'], res.json()['is_default']), (200, 'old', False))
        self.assertEqual(self.client.post(url, {'tax_year': 2025, 'regime': 'new'}, format='json').status_code, 400)
        self.assertEqual(self.client.post(url, {'tax_year': 2026, 'regime': 'xyz'}, format='json').status_code, 400)
        log = AuditLog.objects.get(action='regime_changed')
        self.assertEqual((log.username, log.employee_code, log.detail), ('emp1', 'E1', '2026: old'))
        # once November payroll is approved the choice is frozen
        self.attend(self.e1, NOV)
        self.opening(self.e1, 875000, 35000, date(2026, 10, 1))
        approve_run(self.run_month(NOV), self.fin)
        self.assertEqual(self.client.post(url, {'tax_year': 2026, 'regime': 'new'}, format='json').status_code, 400)
        state = self.client.get(url).json()
        self.assertEqual((state['regime'], state['can_change']), ('old', False))

    def test_declared_amounts_count_until_the_cutoff_month(self):
        self.attend(self.e1, DEC)
        self.opening(self.e1, 1000000, 100000, date(2026, 11, 1))
        self.client.force_authenticate(self.user1)
        self.client.post(f'{ME}regime/', {'tax_year': 2026, 'regime': 'old'}, format='json')
        self.declare(self.user1, '80C', '100000')
        self.declare(self.user1, '80D', '25000')
        run = self.run_month(DEC)
        slip = run.payslips.get(employee=self.e1)
        # as in the existing old-regime test: taxable 13,17,000 -> tax 2,15,904; (2,15,904 - 1,00,000) / 4
        self.assertEqual(self.line(slip, 'TDS'), D('28976'))
        self.assertEqual(slip.net_pay, D('94024.00'))        # 1,25,000 - 1,800 - 200 - 28,976
        # HR verifies 80C at a lower amount; December still uses what was declared
        c80 = InvestmentDeclaration.objects.get(employee=self.e1, category='80C')
        self.assertEqual(self.decide(self.hr, c80.id, 'verify', {'verified_amount': '80000'}).status_code, 200)
        run = calculate_run(run)
        self.assertEqual(self.line(run.payslips.get(employee=self.e1), 'TDS'), D('28976'))

    def test_after_the_cutoff_only_verified_amounts_count(self):
        self.attend(self.e1, JAN)
        # Apr-Dec 2026 earned 9 x 1,25,000 = 11,25,000 elsewhere; 1,00,566 tax deducted so far
        self.opening(self.e1, 1125000, 100566, date(2026, 12, 1))
        self.client.force_authenticate(self.user1)
        self.client.post(f'{ME}regime/', {'tax_year': 2026, 'regime': 'old'}, format='json')
        c80 = self.declare(self.user1, '80C', '100000')
        c80d = self.declare(self.user1, '80D', '25000')
        self.assertEqual(self.decide(self.hr, c80, 'verify', {'verified_amount': '80000'}).status_code, 200)
        self.assertEqual(self.decide(self.hr, c80d, 'reject', {'note': 'No proof'}).status_code, 200)
        slip = self.run_month(JAN).payslips.get(employee=self.e1)
        # 80C counts 80,000 verified + 5,400 PF (3 x 1,800); 80D counts 0; PT 3 x 200 = 600; standard 50,000
        # taxable 15,00,000 - 50,000 - 600 - 85,400 = 13,64,000
        # tax 12,500 + 1,00,000 + 30% of 3,64,000 (1,09,200) = 2,21,700; 4% cess 8,868 -> 2,30,568
        # TDS (2,30,568 - 1,00,566) / 3 months = 43,334
        comp = slip.tds_computation
        self.assertEqual((comp.taxable_income_annual, comp.annual_tax), (D('1364000'), D('230568')))
        self.assertEqual(self.line(slip, 'TDS'), D('43334'))
        via = comp.details['chapter_via']
        self.assertEqual(Decimal(via['80C']), D('85400'))
        self.assertEqual(Decimal(via.get('80D', '0')), D('0'))