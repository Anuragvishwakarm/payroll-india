import csv
import hashlib
import io
import zipfile
from datetime import date
from decimal import Decimal
from unittest import skipUnless

import openpyxl
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import MonthlyAttendance
from apps.audit.models import AuditLog
from apps.employees.models import Employee
from apps.organizations.models import Branch, Company
from apps.salary.models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine
from apps.taxation.models import TdsComputation

from . import exports, files, pdf
from .models import PayrollRun, Payslip, PayslipLine
from .services import approve_run, calculate_run

D = Decimal
Cat = SalaryComponent.Category
Calc = StructureLine.CalcType
FONTS_READY = all((exports.fonts_dir() / name).exists() for name in pdf.FONT_FILES.values())


class PureTests(SimpleTestCase):
    def test_indian_number_format(self):
        self.assertEqual(pdf.inr(D('1234567.5')), '12,34,567.50')
        self.assertEqual(pdf.inr(D('999.5')), '999.50')
        self.assertEqual(pdf.inr(D('125000')), '1,25,000.00')

    def test_amount_in_words(self):
        self.assertEqual(pdf.rupees_in_words(D('48000')), 'Rupees Forty-Eight Thousand Only')
        self.assertEqual(pdf.rupees_in_words(D('125000.50')),
                         'Rupees One Lakh Twenty-Five Thousand and Fifty Paise Only')

    def test_bank_details_are_checked_before_a_file_is_made(self):
        bad = files.BankEntry('E3', 'X', '12', 'bad', '', D('100'))
        with self.assertRaises(files.ExportError) as ctx:
            files.bank_csv([bad], 'Salary')
        self.assertEqual(len(ctx.exception.problems), 3)
        self.assertEqual(files.safe_text('=CMD()'), "'=CMD()")


class ExportBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_statutory_rules')
        cls.company = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        cls.branch = Branch.objects.create(company=cls.company, name='Mumbai', state='Maharashtra')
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
    def make_employee(cls, code, gender, ctc, user=None, bank=('', '', '')):
        employee = Employee.objects.create(
            company=cls.company, branch=cls.branch, employee_code=code, first_name=code, gender=gender,
            date_of_birth=date(1990, 1, 1), date_of_joining=date(2025, 1, 1), user=user, pan='ABCDE1234F',
            bank_name=bank[0], account_number=bank[1], ifsc=bank[2])
        EmployeeSalary.objects.create(company=cls.company, employee=employee, structure=cls.structure,
                                      annual_ctc=ctc, effective_from=date(2025, 1, 1))
        MonthlyAttendance.objects.create(company=cls.company, employee=employee, month=cls.month, lop_days=0)
        return employee

    def two_employees(self):
        self.e1 = self.make_employee('E1', 'F', 600000, user=self.emp_user,
                                     bank=('HDFC Bank', '111111111111', 'HDFC0001234'))
        self.e2 = self.make_employee('E2', 'M', 240000, bank=('ICICI Bank', '222222222222', 'ICIC0004321'))

    def calculated_run(self):
        self.two_employees()
        return calculate_run(PayrollRun.objects.create(company=self.company, month=self.month))

    def approved_run(self):
        return approve_run(self.calculated_run(), self.fin)

    def assert_blocked(self, action):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                action()


class ExportTests(ExportBase):
    def test_bank_file_for_finance_only_and_audited(self):
        run = self.approved_run()
        url = f'/api/payroll/runs/{run.id}/bank-file/'
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_authenticate(self.fin)
        res = self.client.get(url)
        self.assertEqual((res.status_code, res['Content-Type']), (200, 'text/csv'))
        rows = list(csv.reader(io.StringIO(res.content.decode())))
        self.assertEqual(rows[1], ['E1', '111111111111', 'HDFC0001234', 'HDFC Bank', '48000.00',
                                   'Salary Dec 2026', 'E1'])
        self.assertEqual(rows[2], ['E2', '222222222222', 'ICIC0004321', 'ICICI Bank', '18450.00',
                                   'Salary Dec 2026', 'E2'])
        log = AuditLog.objects.get(action='bank_file')
        self.assertEqual((log.username, log.role, log.record_count, log.run_month), ('fin', 'finance', 2, self.month))
        self.assertEqual(log.sha256, hashlib.sha256(res.content).hexdigest())

    def test_bank_file_is_blocked_when_bank_details_are_missing(self):
        self.two_employees()
        Employee.objects.filter(pk=self.e2.pk).update(ifsc='')
        run = approve_run(calculate_run(PayrollRun.objects.create(company=self.company, month=self.month)),
                          self.fin)
        self.client.force_authenticate(self.fin)
        res = self.client.get(f'/api/payroll/runs/{run.id}/bank-file/')
        self.assertEqual(res.status_code, 400)
        self.assertTrue(any('E2' in problem and 'IFSC' in problem for problem in res.json()))
        self.assertFalse(AuditLog.objects.filter(action='bank_file').exists())

    def test_salary_register_totals(self):
        run = self.approved_run()
        self.client.force_authenticate(self.hr)
        res = self.client.get(f'/api/payroll/runs/{run.id}/salary-register/')
        self.assertEqual(res.status_code, 200)
        rows = list(openpyxl.load_workbook(io.BytesIO(res.content)).active.iter_rows(values_only=True))
        start = next(i for i, r in enumerate(rows) if r[0] == 'Employee code')
        header, data = rows[start], rows[start + 1:]
        self.assertEqual([r[0] for r in data], ['E1', 'E2', 'Total'])

        def value(row, name):
            return D(str(row[header.index(name)]))

        self.assertEqual(value(data[0], 'Net pay'), D('48000'))
        self.assertEqual(value(data[1], 'Net pay'), D('18450'))
        total = data[2]
        self.assertEqual(value(total, 'Gross earnings'), D('70000'))      # 50,000 + 20,000
        self.assertEqual(value(total, 'Total deductions'), D('3550'))     # 2,000 + 1,550
        self.assertEqual(value(total, 'Net pay'), D('66450'))
        self.assertEqual(value(total, 'Employer total'), D('3900'))       # 1,950 + 1,950
        self.assertEqual(AuditLog.objects.get(action='salary_register').record_count, 2)

    def test_files_are_refused_until_the_run_is_approved(self):
        run = self.calculated_run()
        self.client.force_authenticate(self.fin)
        for name in ('bank-file', 'salary-register', 'payslips-zip'):
            res = self.client.get(f'/api/payroll/runs/{run.id}/{name}/')
            self.assertEqual(res.status_code, 400, name)
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_audit_log_is_admin_only_and_append_only(self):
        run = self.approved_run()
        self.client.force_authenticate(self.fin)
        self.client.get(f'/api/payroll/runs/{run.id}/bank-file/')
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.get('/api/audit/logs/').status_code, 403)
        self.client.force_authenticate(self.admin)
        res = self.client.get('/api/audit/logs/?action=bank_file')
        self.assertEqual(res.status_code, 200)
        self.assertEqual([r['action'] for r in res.json()], ['bank_file'])
        log = AuditLog.objects.get(action='bank_file')
        self.assert_blocked(lambda: AuditLog.objects.filter(pk=log.pk).update(username='someone else'))
        self.assert_blocked(lambda: AuditLog.objects.filter(pk=log.pk).delete())

    def test_approved_figures_cannot_be_changed_in_the_database(self):
        run = self.approved_run()
        slip = run.payslips.get(employee=self.e1)
        self.assert_blocked(lambda: Payslip.objects.filter(pk=slip.pk).update(net_pay=D('1')))
        self.assert_blocked(lambda: run.payslips.all().delete())
        self.assert_blocked(lambda: PayslipLine.objects.filter(payslip=slip).update(amount=D('1')))
        self.assert_blocked(lambda: PayslipLine.objects.filter(payslip=slip).delete())
        self.assert_blocked(lambda: PayslipLine.objects.create(
            company=self.company, payslip=slip, kind='earning', code='X', name='X', amount=D('5')))
        self.assert_blocked(lambda: TdsComputation.objects.filter(payslip__run=run).update(tds_amount=D('1')))
        self.assertEqual(Payslip.objects.get(pk=slip.pk).net_pay, D('48000.00'))

        locked = None
        self.client.force_authenticate(self.fin)
        self.assertEqual(self.client.post(f'/api/payroll/runs/{run.id}/lock/').status_code, 200)
        locked = PayrollRun.objects.get(pk=run.pk)
        self.assertEqual(locked.status, 'locked')
        self.assert_blocked(lambda: PayrollRun.objects.filter(pk=run.pk).update(month=date(2027, 1, 1)))
        self.assert_blocked(lambda: PayrollRun.objects.filter(pk=run.pk).delete())

    def test_reopen_is_the_only_way_to_change_figures_and_it_is_audited(self):
        run = self.calculated_run()
        base = f'/api/payroll/runs/{run.id}/'
        self.client.force_authenticate(self.fin)
        self.assertEqual(self.client.post(f'{base}approve/').status_code, 200)
        self.assertEqual(self.client.get(f'{base}bank-file/').status_code, 200)
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.post(f'{base}reopen/').status_code, 200)
        self.assertEqual(self.client.post(f'{base}calculate/').status_code, 200)    # allowed again
        self.client.force_authenticate(self.fin)
        self.assertEqual(self.client.get(f'{base}bank-file/').status_code, 400)     # no files while reopened
        self.assertEqual(self.client.post(f'{base}approve/').status_code, 200)
        self.assertEqual(self.client.post(f'{base}lock/').status_code, 200)
        actions = list(AuditLog.objects.order_by('id').values_list('action', flat=True))
        self.assertEqual(actions, ['run_approved', 'bank_file', 'run_reopened', 'run_approved', 'run_locked'])


@skipUnless(FONTS_READY, f'Put the Noto font files in {exports.fonts_dir()} to run the PDF tests.')
class PdfExportTests(ExportBase):
    def slip_url(self, run, employee):
        return f'/api/payroll/payslips/{run.payslips.get(employee=employee).id}/pdf/'

    def test_hr_downloads_a_payslip_pdf_and_it_is_audited(self):
        run = self.approved_run()
        self.client.force_authenticate(self.hr)
        res = self.client.get(self.slip_url(run, self.e1))
        self.assertEqual((res.status_code, res['Content-Type']), (200, 'application/pdf'))
        self.assertTrue(res.content.startswith(b'%PDF'))
        self.assertIn('payslip_E1_2026-12.pdf', res['Content-Disposition'])
        log = AuditLog.objects.get(action='payslip_pdf')
        self.assertEqual((log.username, log.employee_code, log.record_count), ('hr', 'E1', 1))
        self.assertEqual(log.sha256, hashlib.sha256(res.content).hexdigest())

    def test_pdf_is_refused_until_the_run_is_approved(self):
        run = self.calculated_run()
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.get(self.slip_url(run, self.e1)).status_code, 400)

    def test_employee_downloads_only_their_own_payslip(self):
        run = self.approved_run()
        self.client.force_authenticate(self.emp_user)
        self.assertEqual(self.client.get(self.slip_url(run, self.e1)).status_code, 200)
        self.assertEqual(self.client.get(self.slip_url(run, self.e2)).status_code, 404)
        self.assertEqual(AuditLog.objects.get(action='payslip_pdf').role, 'employee')

    def test_zip_has_one_pdf_per_employee(self):
        run = self.approved_run()
        self.client.force_authenticate(self.fin)
        res = self.client.get(f'/api/payroll/runs/{run.id}/payslips-zip/')
        self.assertEqual(res.status_code, 200)
        names = zipfile.ZipFile(io.BytesIO(res.content)).namelist()
        self.assertEqual(names, ['payslip_E1_2026-12.pdf', 'payslip_E2_2026-12.pdf'])
        self.assertEqual(AuditLog.objects.get(action='payslips_zip').record_count, 2)