import calendar
import hashlib
import io
from datetime import date
from decimal import Decimal

import openpyxl
from django.core.management import call_command
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import MonthlyAttendance
from apps.audit.models import AuditLog
from apps.employees.models import Employee
from apps.organizations.models import Branch, Company
from apps.payroll.models import PayrollRun, Payslip, PayslipLine
from apps.payroll.services import approve_run, calculate_run
from apps.salary.models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine
from apps.taxation.models import TdsComputation

from . import exports, files

D = Decimal
Cat = SalaryComponent.Category
Calc = StructureLine.CalcType
BASE = '/api/reports/'


def table(ws, header):
    """Rows below the row whose first cell is `header`."""
    rows = list(ws.iter_rows(values_only=True))
    start = next(i for i, r in enumerate(rows) if r[0] == header)
    return rows[start + 1:]


def num(value):
    return None if value is None else D(str(value))


class PureTests(SimpleTestCase):
    def test_ecr_line_has_eleven_fields_in_whole_rupees(self):
        row = files.EcrRow('E1', 'Asha #Rao~', '100000000001', D('50000'), D('15000.00'), D('15000'),
                           D('15000'), D('1800'), D('1250'), D('550'), D('2.5'))
        self.assertEqual(files.ecr_text([row]),
                         b'100000000001#~#Asha Rao#~#50000#~#15000#~#15000#~#15000#~#1800#~#1250#~#550#~#3#~#0\n')

    def test_ecr_refuses_a_bad_uan(self):
        row = files.EcrRow('E9', 'X', '123', D(1), D(1), D(1), D(1), D(1), D(1), D(1), D(0))
        with self.assertRaises(files.ExportError) as ctx:
            files.ecr_text([row])
        self.assertEqual(len(ctx.exception.problems), 1)

    def test_rounding_helpers(self):
        self.assertEqual((files.whole(D('2.5')), files.whole(D('2.4'))), (3, 2))
        self.assertEqual(files.percent(D('2000'), D('48000')), D('4.17'))   # 4.1666...
        self.assertIsNone(files.percent(D('5'), D('0')))

    def test_quarters_follow_the_tax_year(self):
        self.assertEqual(exports.quarter_months(2026, 3), [date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)])
        self.assertEqual(exports.quarter_months(2026, 4), [date(2027, 1, 1), date(2027, 2, 1), date(2027, 3, 1)])

    def test_variance_remarks(self):
        def flag(*figures):
            return files.variance_flag(files.VarianceRow('E', 'n', *figures))
        self.assertEqual(flag(None, D(1), None, D(1)), 'New this month')
        self.assertEqual(flag(D(1), None, D(1), None), 'Not paid this month')
        self.assertEqual(flag(D(1), D(2), D(1), D(2)), 'Gross changed')
        self.assertEqual(flag(D(2), D(2), D(1), D(2)), 'Net changed')
        self.assertEqual(flag(D(2), D(2), D(2), D(2)), '')


class ReportBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_statutory_rules')
        cls.company = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        cls.branch = Branch.objects.create(company=cls.company, name='Mumbai', state='Maharashtra',
                                           pt_registration_number='27123456789P')
        cls.month = date(2026, 12, 1)
        make = User.objects.create_user
        cls.admin = make('admin', password='x', company=cls.company, role=User.Role.COMPANY_ADMIN)
        cls.hr = make('hr', password='x', company=cls.company, role=User.Role.HR)
        cls.fin = make('fin', password='x', company=cls.company, role=User.Role.FINANCE)
        cls.emp_user = make('emp', password='x', company=cls.company, role=User.Role.EMPLOYEE)
        cls.structure = SalaryStructure.objects.create(company=cls.company, name='Std')
        for code, cat, calc, value in [('BASIC', Cat.BASIC, Calc.PERCENT_OF_CTC, 50),
                                       ('HRA', Cat.HRA, Calc.PERCENT_OF_BASIC, 40),
                                       ('CONV', Cat.ALLOWANCE, Calc.FIXED, 1600),
                                       ('SPL', Cat.ALLOWANCE, Calc.BALANCE, 0)]:
            comp = SalaryComponent.objects.create(company=cls.company, code=code, name=code, category=cat)
            StructureLine.objects.create(company=cls.company, structure=cls.structure, component=comp,
                                         calc_type=calc, value=value)

    @classmethod
    def plain_employee(cls, code, first, last, gender, **extra):
        return Employee.objects.create(
            company=cls.company, branch=cls.branch, employee_code=code, first_name=first, last_name=last,
            gender=gender, date_of_birth=date(1990, 1, 1), date_of_joining=date(2025, 1, 1),
            pan='ABCDE1234F', **extra)

    def make_employees(self):
        """E1: female, CTC 6,00,000, gross 50,000. E2: male, CTC 2,40,000, gross 20,000, ESI covered."""
        specs = [('E1', 'Asha', 'Rao', 'F', 600000, '100000000001', ''),
                 ('E2', 'Ravi', 'Shah', 'M', 240000, '100000000002', '1234567890')]
        made = []
        for code, first, last, gender, ctc, uan, esi in specs:
            emp = self.plain_employee(code, first, last, gender, uan=uan, esi_number=esi)
            EmployeeSalary.objects.create(company=self.company, employee=emp, structure=self.structure,
                                          annual_ctc=ctc, effective_from=date(2025, 1, 1))
            MonthlyAttendance.objects.create(company=self.company, employee=emp, month=self.month, lop_days=0)
            made.append(emp)
        self.e1, self.e2 = made

    def calculated_run(self):
        self.make_employees()
        return calculate_run(PayrollRun.objects.create(company=self.company, month=self.month))

    def approved_run(self):
        return approve_run(self.calculated_run(), self.fin)

    def get(self, user, url):
        self.client.force_authenticate(user)
        return self.client.get(url)


class EngineReportTests(ReportBase):
    def test_pf_ecr_matches_hand_numbers_and_is_audited(self):
        run = self.approved_run()
        res = self.get(self.hr, f'{BASE}runs/{run.id}/pf-ecr/')
        self.assertEqual((res.status_code, res['Content-Type']), (200, 'text/plain; charset=utf-8'))
        # E1: PF wages capped at 15,000: EE 12% = 1,800; EPS 8.33% = 1,249.5 -> 1,250; EPF share 1,800 - 1,250 = 550
        # E2: wages 10,000: EE 1,200; EPS 833.0 -> 833; EPF share 1,200 - 833 = 367; month fully paid, so NCP 0
        self.assertEqual(res.content.decode().splitlines(), [
            '100000000001#~#Asha Rao#~#50000#~#15000#~#15000#~#15000#~#1800#~#1250#~#550#~#0#~#0',
            '100000000002#~#Ravi Shah#~#20000#~#10000#~#10000#~#10000#~#1200#~#833#~#367#~#0#~#0'])
        log = AuditLog.objects.get(action='pf_ecr')
        self.assertEqual((log.username, log.role, log.record_count, log.run_month, log.file_name),
                         ('hr', 'hr', 2, self.month, 'pf_ecr_2026-12.txt'))
        self.assertEqual(log.sha256, hashlib.sha256(res.content).hexdigest())

    def test_esi_return_lists_only_covered_employees(self):
        run = self.approved_run()
        res = self.get(self.fin, f'{BASE}runs/{run.id}/esi-return/')
        self.assertEqual(res.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(res.content))
        upload = list(wb['Upload'].iter_rows(values_only=True))
        self.assertEqual(len(upload), 2)    # header + E2; E1 earns 50,000, above the 21,000 limit
        self.assertEqual(upload[1], ('1234567890', 'Ravi Shah', 31, 20000, None, None))
        rows = table(wb['Summary'], 'Employee code')
        # 20,000 x 0.75% = 150; 20,000 x 3.25% = 650; total 800
        self.assertEqual([num(v) for v in rows[0][3:]], [D(31), D(20000), D(150), D(650), D(800)])
        self.assertEqual([num(v) for v in rows[1][4:]], [D(20000), D(150), D(650), D(800)])   # Total row
        self.assertEqual(AuditLog.objects.get(action='esi_return').record_count, 1)

    def test_pt_challan_totals(self):
        run = self.approved_run()
        res = self.get(self.admin, f'{BASE}runs/{run.id}/pt-challan/')
        self.assertEqual(res.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(res.content))
        challan = table(wb['Challan'], 'State')
        self.assertEqual(challan[0][:3], ('Maharashtra', '27123456789P', 2))
        self.assertEqual((num(challan[0][3]), num(challan[0][4])), (D(70000), D(400)))   # 50,000+20,000; 200+200
        self.assertEqual(num(challan[1][4]), D(400))
        detail = table(wb['Employee detail'], 'Employee code')
        self.assertEqual(detail[0][:5], ('E1', 'Asha Rao', 'Female', 'Mumbai', 'Maharashtra'))
        self.assertEqual(num(detail[1][6]), D(200))

    def test_missing_details_block_the_file_and_write_no_audit_entry(self):
        run = self.approved_run()
        Employee.objects.filter(pk=self.e1.pk).update(uan='')
        Employee.objects.filter(pk=self.e2.pk).update(esi_number='')
        Branch.objects.filter(pk=self.branch.pk).update(pt_registration_number='')
        for name, who, word in (('pf-ecr', 'E1', 'UAN'), ('esi-return', 'E2', 'ESI'),
                                ('pt-challan', 'Mumbai', 'PT registration')):
            res = self.get(self.hr, f'{BASE}runs/{run.id}/{name}/')
            self.assertEqual(res.status_code, 400, name)
            self.assertTrue(any(who in p and word in p for p in res.json()), name)
        self.assertEqual(AuditLog.objects.count(), 3 - 3 + AuditLog.objects.filter(action='run_approved').count())
        self.assertFalse(AuditLog.objects.filter(action__in=['pf_ecr', 'esi_return', 'pt_challan']).exists())

    def test_unapproved_runs_and_employees_are_refused(self):
        run = self.calculated_run()
        for name in ('pf-ecr', 'esi-return', 'pt-challan', 'variance'):
            self.assertEqual(self.get(self.fin, f'{BASE}runs/{run.id}/{name}/').status_code, 400, name)
        self.assertEqual(AuditLog.objects.count(), 0)
        approve_run(run, self.fin)
        for user in (self.hr, self.fin, self.admin):
            self.assertEqual(self.get(user, f'{BASE}runs/{run.id}/pf-ecr/').status_code, 200, user.username)
        self.assertEqual(self.get(self.emp_user, f'{BASE}runs/{run.id}/pf-ecr/').status_code, 403)
        self.assertEqual(AuditLog.objects.filter(action='pf_ecr').count(), 3)

    def test_another_companys_run_is_not_found(self):
        other = Company.objects.create(name='B', legal_name='B Ltd', state='Maharashtra')
        run = PayrollRun.objects.create(company=other, month=self.month)
        self.assertEqual(self.get(self.hr, f'{BASE}runs/{run.id}/pf-ecr/').status_code, 404)

    def test_variance_needs_the_previous_month(self):
        run = self.approved_run()
        res = self.get(self.hr, f'{BASE}runs/{run.id}/variance/')
        self.assertEqual(res.status_code, 400)
        self.assertIn('November 2026', res.json()[0])


class SyntheticReportTests(ReportBase):
    """Approved runs built straight from chosen figures, so the expected numbers are plain arithmetic."""

    def synthetic_run(self, month, slips):
        """slips = [(employee, gross, tds)]. TDS is the only deduction; gross is also the taxable pay."""
        run = PayrollRun.objects.create(company=self.company, month=month)
        days = calendar.monthrange(month.year, month.month)[1]
        for employee, gross, tds in slips:
            slip = Payslip.objects.create(
                company=self.company, run=run, employee=employee, month_days=days, paid_days=D(days),
                lop_days=D(0), gross_earnings=D(gross), total_deductions=D(tds), net_pay=D(gross) - D(tds),
                employer_contributions=D(0))
            PayslipLine.objects.create(company=self.company, payslip=slip, kind='earning', code='BASIC',
                                       name='Basic', amount=D(gross))
            if tds:
                PayslipLine.objects.create(company=self.company, payslip=slip, kind='deduction', code='TDS',
                                           name='Income tax (TDS)', amount=D(tds))
            TdsComputation.objects.create(
                company=self.company, payslip=slip, employee=employee, tax_year=2026, month=month, regime='new',
                taxable_income_month=D(gross), taxable_income_annual=D(0), annual_tax=D(0), tds_amount=D(tds))
        PayrollRun.objects.filter(pk=run.pk).update(status=PayrollRun.Status.APPROVED)
        return run

    def three_people(self):
        return (self.plain_employee('E1', 'Asha', 'Rao', 'F'), self.plain_employee('E2', 'Ravi', 'Shah', 'M'),
                self.plain_employee('E3', 'Meena', 'Iyer', 'F'))

    def two_months(self):
        e1, e2, e3 = self.three_people()
        self.synthetic_run(date(2026, 11, 1), [(e1, 50000, 1000), (e2, 20000, 0)])
        return e1, self.synthetic_run(date(2026, 12, 1), [(e1, 52000, 1500), (e3, 10000, 0)])

    def test_variance_against_the_previous_month(self):
        _, dec = self.two_months()
        res = self.get(self.hr, f'{BASE}runs/{dec.id}/variance/')
        self.assertEqual(res.status_code, 200)
        ws = openpyxl.load_workbook(io.BytesIO(res.content))['Variance']
        rows = table(ws, 'Employee code')
        figures = lambda row: [num(v) for v in row[2:10]]   # noqa: E731
        # Nov net: E1 50,000-1,000 = 49,000; E2 20,000.  Dec net: E1 52,000-1,500 = 50,500; E3 10,000.
        self.assertEqual(figures(rows[0]), [D(50000), D(52000), D(2000), D('4.00'),
                                            D(49000), D(50500), D(1500), D('3.06')])    # 1,500 / 49,000 = 3.06%
        self.assertEqual(rows[0][10], 'Gross changed')
        self.assertEqual(figures(rows[1]), [D(20000), D(0), D(-20000), D('-100'),
                                            D(20000), D(0), D(-20000), D('-100')])
        self.assertEqual(rows[1][10], 'Not paid this month')
        self.assertEqual(figures(rows[2]), [D(0), D(10000), D(10000), None, D(0), D(10000), D(10000), None])
        self.assertEqual(rows[2][10], 'New this month')
        # gross 70,000 -> 62,000 (-8,000 = -11.43%); net 69,000 -> 60,500 (-8,500 = -12.32%)
        self.assertEqual(rows[3][0], 'Total')
        self.assertEqual(figures(rows[3]), [D(70000), D(62000), D(-8000), D('-11.43'),
                                            D(69000), D(60500), D(-8500), D('-12.32')])
        log = AuditLog.objects.get(action='variance_report')
        self.assertEqual((log.record_count, log.file_name, log.run_month),
                         (3, 'variance_2026-11_to_2026-12.xlsx', date(2026, 12, 1)))
        self.assertEqual(log.sha256, hashlib.sha256(res.content).hexdigest())

    def test_tds_return_for_a_quarter(self):
        self.two_months()          # October has no run, so Q3 (Oct to Dec) has two months
        res = self.get(self.hr, f'{BASE}tds-return/?tax_year=2026&quarter=3')
        self.assertEqual(res.status_code, 200)
        wb = openpyxl.load_workbook(io.BytesIO(res.content))
        self.assertEqual(wb.sheetnames, ['Quarter summary', 'Monthly detail', 'Monthly deposits'])
        self.assertIn('Tax year 2026-27, Q3 (Oct-Dec)', wb['Quarter summary']['A2'].value)
        self.assertIn('Months missing: Oct 2026', wb['Quarter summary']['A2'].value)

        summary = table(wb['Quarter summary'], 'Employee code')
        self.assertEqual([r[0] for r in summary], ['E1', 'E2', 'E3', 'Total'])
        self.assertEqual(summary[0][:4], ('E1', 'Asha Rao', 'ABCDE1234F', 'new'))
        self.assertEqual([(num(r[4]), num(r[5])) for r in summary],
                         [(D(102000), D(2500)),    # E1: 50,000 + 52,000 taxable; 1,000 + 1,500 TDS
                          (D(20000), D(0)), (D(10000), D(0)), (D(132000), D(2500))])

        detail = table(wb['Monthly detail'], 'Employee code')
        self.assertEqual([(r[0], r[3]) for r in detail],
                         [('E1', 'Nov 2026'), ('E1', 'Dec 2026'), ('E2', 'Nov 2026'), ('E3', 'Dec 2026'),
                          ('Total', None)])
        self.assertEqual((num(detail[1][5]), num(detail[1][6])), (D(52000), D(1500)))

        deposits = table(wb['Monthly deposits'], 'Month')
        self.assertEqual([(r[0], r[1], num(r[2])) for r in deposits],
                         [('Nov 2026', 1, D(1000)), ('Dec 2026', 1, D(1500)), ('Total', None, D(2500))])

        log = AuditLog.objects.get(action='tds_return')
        self.assertEqual((log.record_count, log.file_name, log.run_ref), (3, 'tds_return_2026-27_Q3.xlsx', None))
        self.assertEqual(log.sha256, hashlib.sha256(res.content).hexdigest())

    def test_tds_return_is_blocked_when_pan_is_missing(self):
        e1, _ = self.two_months()
        Employee.objects.filter(pk=e1.pk).update(pan='')
        res = self.get(self.hr, f'{BASE}tds-return/?tax_year=2026&quarter=3')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(len(res.json()), 1)             # E1 has two payslips but is listed once
        self.assertIn('E1', res.json()[0])
        self.assertIn('PAN', res.json()[0])
        self.assertFalse(AuditLog.objects.filter(action='tds_return').exists())

    def test_tds_return_checks_its_inputs_and_roles(self):
        self.two_months()
        for query in ('', '?tax_year=2026', '?tax_year=2026&quarter=5', '?tax_year=abc&quarter=1',
                      '?tax_year=2026&quarter=1'):        # last one: no runs in April to June
            self.assertEqual(self.get(self.hr, f'{BASE}tds-return/{query}').status_code, 400, query)
        self.assertEqual(self.get(self.emp_user, f'{BASE}tds-return/?tax_year=2026&quarter=3').status_code, 403)
        self.assertEqual(AuditLog.objects.count(), 0)