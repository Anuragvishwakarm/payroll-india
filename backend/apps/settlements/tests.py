import csv
import hashlib
import io
from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from unittest import skipUnless

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import LeaveBalance, LeaveType, MonthlyAttendance
from apps.audit.models import AuditLog
from apps.employees.models import Employee
from apps.organizations.models import Branch, Company
from apps.payroll import exports as payroll_exports
from apps.payroll import pdf as payroll_pdf
from apps.payroll.models import PayrollRun
from apps.payroll.services import approve_run, calculate_run
from apps.salary.models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine
from apps.taxation.models import TdsComputation

from . import calculator as calc
from .models import Settlement, SettlementItem, SettlementLine

D = Decimal
Cat = SalaryComponent.Category
Calc = StructureLine.CalcType
URL = '/api/settlements/'
FONTS_READY = all((payroll_exports.fonts_dir() / name).exists() for name in payroll_pdf.FONT_FILES.values())
RULE = SimpleNamespace(
    gratuity_days=D('15'), gratuity_divisor=D('26'), gratuity_min_years=5, gratuity_round_months=6,
    gratuity_cap=D('2000000'), gratuity_exempt_limit=D('2000000'), leave_divisor=D('30'),
    leave_exempt_limit=D('2500000'), leave_exempt_months=10, notice_divisor=D('30'))


class PureTests(SimpleTestCase):
    def test_service_is_counted_to_the_end_of_the_last_working_day(self):
        self.assertEqual(calc.completed_service(date(2019, 6, 1), date(2026, 12, 15)), (7, 6))
        self.assertEqual(calc.completed_service(date(2020, 1, 1), date(2024, 12, 31)), (5, 0))
        self.assertEqual(calc.completed_service(date(2020, 1, 1), date(2024, 12, 30)), (4, 11))
        self.assertEqual(calc.gratuity_years(7, 6, RULE), 8)    # 6 months or more rounds up
        self.assertEqual(calc.gratuity_years(7, 5, RULE), 7)

    def test_gratuity_amount_and_cap(self):
        # 25,000 x 15 x 8 / 26 = 115,384.6 -> 115,385
        self.assertEqual(calc.gratuity_statutory(D('25000'), 8, RULE), D('115385'))
        # 1,000,000 x 15 x 30 / 26 = 17,307,692 -> capped at 20 lakh
        self.assertEqual(calc.gratuity_statutory(D('1000000'), 30, RULE), D('2000000'))

    def test_gratuity_eligibility_and_exemption(self):
        self.assertFalse(calc.gratuity_eligible(4, 'resignation', RULE))
        self.assertTrue(calc.gratuity_eligible(5, 'resignation', RULE))
        self.assertTrue(calc.gratuity_eligible(1, 'death', RULE))
        # paid 150,000 but the statutory amount is 115,385: only 115,385 is tax free
        self.assertEqual(calc.gratuity_exempt(D('150000'), D('115385'), RULE), D('115385'))

    def test_leave_encashment_and_exemption(self):
        self.assertEqual(calc.leave_amount(D('15'), D('25000'), RULE), D('12500.00'))     # 15 x 25,000 / 30
        self.assertEqual(calc.leave_amount(D('10'), D('20000'), RULE), D('6666.67'))      # 6,666.666...
        # 30 lakh paid: least of 30 lakh, 25 lakh limit and 10 x 25,000 = 2.5 lakh
        self.assertEqual(calc.leave_exempt(D('3000000'), D('25000'), RULE), D('250000.00'))
        self.assertEqual(calc.leave_days(D('15'), cap=D('10')), D('10'))
        self.assertEqual(calc.leave_days(D('15'), cap=D('10'), override=D('12')), D('12'))
        self.assertEqual(calc.leave_days(D('-2')), D('0'))

    def test_notice_recovery(self):
        self.assertEqual(calc.notice_recovery(D('60'), D('45'), D('50000'), RULE), (D('15'), D('25000.00')))
        self.assertEqual(calc.notice_recovery(D('30'), D('45'), D('50000'), RULE), (D('0'), D('0.00')))


class SettlementBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_statutory_rules')
        cls.company = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        cls.branch = Branch.objects.create(company=cls.company, name='Mumbai', state='Maharashtra')
        cls.dec = date(2026, 12, 1)
        make = User.objects.create_user
        cls.admin = make('admin', password='x', company=cls.company, role=User.Role.COMPANY_ADMIN)
        cls.hr = make('hr', password='x', company=cls.company, role=User.Role.HR)
        cls.fin = make('fin', password='x', company=cls.company, role=User.Role.FINANCE)
        cls.emp_user = make('emp', password='x', company=cls.company, role=User.Role.EMPLOYEE)
        cls.structure = SalaryStructure.objects.create(company=cls.company, name='Std')
        for code, cat, calc_type, value in [('BASIC', Cat.BASIC, Calc.PERCENT_OF_CTC, 50),
                                            ('HRA', Cat.HRA, Calc.PERCENT_OF_BASIC, 40),
                                            ('CONV', Cat.ALLOWANCE, Calc.FIXED, 1600),
                                            ('SPL', Cat.ALLOWANCE, Calc.BALANCE, 0)]:
            comp = SalaryComponent.objects.create(company=cls.company, code=code, name=code, category=cat)
            StructureLine.objects.create(company=cls.company, structure=cls.structure, component=comp,
                                         calc_type=calc_type, value=value)
        cls.leave_type = LeaveType.objects.create(company=cls.company, code='EL', name='Earned leave',
                                                  is_paid=True, annual_quota=18, is_encashable=True)

    def leaver(self, joining=date(2019, 6, 1), exit_date=date(2026, 12, 15), run=True, reason='resignation',
               required=60, served=45):
        """E1: female, CTC 6,00,000 (basic 25,000, gross 50,000 a month), leaves mid-December 2026
        with 15 days of earned leave. The December payroll run is approved when `run` is true."""
        emp = Employee.objects.create(
            company=self.company, branch=self.branch, employee_code='E1', first_name='Asha', last_name='Rao',
            gender='F', date_of_birth=date(1990, 1, 1), date_of_joining=joining, date_of_exit=exit_date,
            status=Employee.Status.EXITED, pan='ABCDE1234F', bank_name='HDFC Bank',
            account_number='111111111111', ifsc='HDFC0001234')
        EmployeeSalary.objects.create(company=self.company, employee=emp, structure=self.structure,
                                      annual_ctc=600000, effective_from=joining)
        MonthlyAttendance.objects.create(company=self.company, employee=emp, month=self.dec, lop_days=0)
        LeaveBalance.objects.create(company=self.company, employee=emp, leave_type=self.leave_type,
                                    leave_year=2026, opening=0, credited=18, used=3)
        self.emp, self.run = emp, None
        if run:
            self.run = approve_run(
                calculate_run(PayrollRun.objects.create(company=self.company, month=self.dec)), self.fin)
        return Settlement.objects.create(company=self.company, employee=emp, exit_reason=reason,
                                         notice_days_required=required, notice_days_served=served)

    def add_item(self, settlement, kind, name, amount, taxable=True):
        return SettlementItem.objects.create(company=self.company, settlement=settlement, kind=kind,
                                             name=name, amount=D(amount), is_taxable=taxable)

    def act(self, user, settlement, name, method='post', **kwargs):
        self.client.force_authenticate(user)
        return getattr(self.client, method)(f'{URL}records/{settlement.id}/{name}/', **kwargs)

    @staticmethod
    def lines(res):
        return [(l['code'], D(l['amount'])) for l in res.json()['lines']]

    def assert_blocked(self, action):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                action()


class SettlementCalculationTests(SettlementBase):
    def test_hand_checked_settlement(self):
        s = self.leaver()
        self.add_item(s, 'earning', 'Referral bonus', 5000)
        self.add_item(s, 'deduction', 'Laptop recovery', 8000)
        res = self.act(self.hr, s, 'calculate')
        self.assertEqual(res.status_code, 200)
        # leave 15 days x 25,000 / 30 = 12,500; gratuity 7 years 6 months counts as 8: 25,000 x 15 x 8 / 26 = 115,385
        # notice: 15 unserved days x 50,000 / 30 = 25,000; no tax: the year's taxable pay is far below the rebate limit
        self.assertEqual(self.lines(res), [
            ('LEAVE_ENC', D('12500')), ('GRATUITY', D('115385')), ('MANUAL', D('5000')),
            ('NOTICE_REC', D('25000')), ('MANUAL', D('8000'))])
        data = res.json()
        self.assertEqual((D(data['gross_earnings']), D(data['total_deductions']), D(data['net_payable'])),
                         (D('132885'), D('33000'), D('99885')))
        self.assertEqual(D(data['taxable_total']), D('5000'))     # leave and gratuity are fully exempt
        self.assertEqual((data['details']['service_years'], data['details']['service_months'],
                          data['details']['gratuity_years']), (7, 6, 8))
        self.assertEqual(data['status'], 'calculated')
        self.assertEqual(data['exit_date'], '2026-12-15')

    def test_tax_on_a_large_taxable_item_is_hand_checked(self):
        s = self.leaver(required=0, served=0)
        self.add_item(s, 'earning', 'Exit bonus', 1500000)
        res = self.act(self.hr, s, 'calculate')
        self.assertEqual(res.status_code, 200)
        # The December payslip already counted taxable pay of 24,193.54 (15/31 of 50,000) with no tax.
        self.assertEqual(TdsComputation.objects.get(payslip__run=self.run).taxable_income_month, D('24193.54'))
        # Income 24,193.54 + 1,500,000 = 1,524,193.54; less standard deduction 75,000 = 1,449,193.54 -> 1,449,190
        # New regime tax: 4-8L 5% = 20,000; 8-12L 10% = 40,000; 12L to 1,449,190 at 15% = 37,378.50 -> 97,378.50
        # Cess 4% = 3,895.14 -> 101,273.64 -> 101,274; nothing deducted so far, one month left.
        self.assertEqual(self.lines(res), [('LEAVE_ENC', D('12500')), ('GRATUITY', D('115385')),
                                           ('MANUAL', D('1500000')), ('TDS', D('101274'))])
        data = res.json()
        self.assertEqual(D(data['details']['tax']['annual_tax']), D('101274'))
        self.assertEqual((D(data['gross_earnings']), D(data['net_payable'])), (D('1627885'), D('1526611')))

    def test_waiving_the_notice_recovery_is_audited_and_forces_a_recalculation(self):
        s = self.leaver()
        self.assertEqual(D(self.act(self.hr, s, 'calculate').json()['net_payable']), D('102885'))  # 127,885 - 25,000
        res = self.act(self.hr, s, 'waive-notice', data={'waived': True, 'note': 'Agreed with manager'},
                       format='json')
        self.assertEqual((res.status_code, res.json()['status'], res.json()['notice_waived']),
                         (200, 'draft', True))
        log = AuditLog.objects.get(action='notice_waiver')
        self.assertEqual((log.username, log.settlement_ref, log.employee_code), ('hr', s.id, 'E1'))
        res = self.act(self.hr, s, 'calculate')
        self.assertEqual(self.lines(res), [('LEAVE_ENC', D('12500')), ('GRATUITY', D('115385'))])
        self.assertEqual(D(res.json()['net_payable']), D('127885'))

    def test_gratuity_needs_five_years_unless_death(self):
        s = self.leaver(joining=date(2023, 1, 1))       # 3 years 11 months of service
        res = self.act(self.hr, s, 'calculate')
        self.assertNotIn('GRATUITY', [code for code, _ in self.lines(res)])
        self.assertTrue(any('Gratuity is not payable' in w for w in res.json()['warnings']))
        self.client.force_authenticate(self.hr)
        res = self.client.patch(f'{URL}records/{s.id}/', {'exit_reason': 'death'}, format='json')
        self.assertEqual((res.status_code, res.json()['status']), (200, 'draft'))
        res = self.act(self.hr, s, 'calculate')
        # 3 years 11 months counts as 4 years: 25,000 x 15 x 4 / 26 = 57,692.3 -> 57,692
        self.assertIn(('GRATUITY', D('57692')), self.lines(res))

    def test_calculation_waits_for_the_exit_date_and_the_final_payroll_run(self):
        s = self.leaver(run=False)
        res = self.act(self.hr, s, 'calculate')
        self.assertEqual(res.status_code, 400)
        self.assertIn('December 2026', res.json()[0])
        Employee.objects.filter(pk=self.emp.pk).update(date_of_exit=None)
        res = self.act(self.hr, s, 'calculate')
        self.assertEqual(res.status_code, 400)
        self.assertIn('exit date', res.json()[0])


class SettlementWorkflowTests(SettlementBase):
    def test_roles(self):
        s = self.leaver()
        self.client.force_authenticate(self.emp_user)
        self.assertEqual(self.client.get(f'{URL}records/').status_code, 403)
        self.assertEqual(self.act(self.fin, s, 'calculate').status_code, 403)      # finance cannot prepare
        self.assertEqual(self.act(self.hr, s, 'calculate').status_code, 200)
        self.assertEqual(self.act(self.hr, s, 'approve').status_code, 403)         # HR cannot approve
        self.assertEqual(self.act(self.fin, s, 'approve').status_code, 200)

    def test_approve_files_reopen_and_lock_are_audited_and_immutable(self):
        s = self.leaver()
        self.act(self.hr, s, 'calculate')
        self.assertEqual(self.act(self.fin, s, 'approve').json()['status'], 'approved')

        # approved figures cannot be changed in the database
        self.assert_blocked(lambda: SettlementLine.objects.filter(settlement=s).update(amount=D('1')))
        self.assert_blocked(lambda: SettlementLine.objects.filter(settlement=s).delete())
        self.assert_blocked(lambda: Settlement.objects.filter(pk=s.pk).update(net_payable=D('1')))
        self.assert_blocked(lambda: Settlement.objects.filter(pk=s.pk).delete())
        self.assert_blocked(lambda: self.add_item(s, 'earning', 'Late addition', 10))

        res = self.act(self.fin, s, 'bank-file', method='get')
        self.assertEqual((res.status_code, res['Content-Type']), (200, 'text/csv'))
        rows = list(csv.reader(io.StringIO(res.content.decode())))
        self.assertEqual(rows[1], ['Asha Rao', '111111111111', 'HDFC0001234', 'HDFC Bank', '102885.00',
                                   'Settlement E1', 'E1'])
        log = AuditLog.objects.get(action='settlement_bank')
        self.assertEqual((log.username, log.record_count, log.settlement_ref), ('fin', 1, s.id))
        self.assertEqual(log.sha256, hashlib.sha256(res.content).hexdigest())
        self.assertEqual(self.act(self.hr, s, 'bank-file', method='get').status_code, 403)

        self.assertEqual(self.act(self.hr, s, 'reopen').json()['status'], 'calculated')
        self.assertEqual(self.act(self.fin, s, 'bank-file', method='get').status_code, 400)   # no files while reopened
        self.assertEqual(self.act(self.hr, s, 'calculate').status_code, 200)
        self.assertEqual(self.act(self.fin, s, 'approve').status_code, 200)
        self.assertEqual(self.act(self.fin, s, 'lock').json()['status'], 'locked')
        self.assert_blocked(lambda: Settlement.objects.filter(pk=s.pk).update(notice_days_served=D('1')))
        self.assertEqual(list(AuditLog.objects.order_by('id').values_list('action', flat=True)),
                         ['settlement_approved', 'settlement_bank', 'settlement_reopened',
                          'settlement_approved', 'settlement_locked'])

    def test_editing_an_input_forces_a_recalculation_before_approval(self):
        s = self.leaver()
        self.act(self.hr, s, 'calculate')
        self.client.force_authenticate(self.hr)
        res = self.client.post(f'{URL}items/', {'settlement': s.id, 'kind': 'earning', 'name': 'Bonus',
                                                'amount': '1000', 'is_taxable': True}, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(Settlement.objects.get(pk=s.pk).status, 'draft')
        res = self.act(self.fin, s, 'approve')
        self.assertEqual(res.status_code, 400)
        self.assertIn('calculated', res.json()[0])

    def test_a_run_with_an_approved_settlement_cannot_be_reopened(self):
        s = self.leaver()
        self.act(self.hr, s, 'calculate')
        self.act(self.fin, s, 'approve')
        self.client.force_authenticate(self.hr)
        res = self.client.post(f'/api/payroll/runs/{self.run.id}/reopen/')
        self.assertEqual(res.status_code, 400)
        self.assertIn('settlement', res.json()[0].lower())

    @skipUnless(FONTS_READY, f'Put the Noto font files in {payroll_exports.fonts_dir()} to run the PDF test.')
    def test_statement_pdf_is_audited(self):
        s = self.leaver()
        self.assertEqual(self.act(self.hr, s, 'statement-pdf', method='get').status_code, 400)   # not approved yet
        self.act(self.hr, s, 'calculate')
        self.act(self.fin, s, 'approve')
        res = self.act(self.hr, s, 'statement-pdf', method='get')
        self.assertEqual((res.status_code, res['Content-Type']), (200, 'application/pdf'))
        self.assertTrue(res.content.startswith(b'%PDF'))
        log = AuditLog.objects.get(action='settlement_pdf')
        self.assertEqual((log.username, log.record_count, log.file_name), ('hr', 1, 'fnf_statement_E1.pdf'))
        self.assertEqual(log.sha256, hashlib.sha256(res.content).hexdigest())