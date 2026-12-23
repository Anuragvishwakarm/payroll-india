from datetime import date
from decimal import Decimal

from django.core.management import call_command
from django.test import SimpleTestCase
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.attendance.models import MonthlyAttendance
from apps.employees.models import Employee
from apps.organizations.models import Branch, Company
from apps.payroll.engine import PayrollError
from apps.payroll.models import PayrollRun
from apps.payroll.services import approve_run, calculate_run
from apps.salary.models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine

from . import calculator as calc
from . import services
from .models import InvestmentDeclaration, TaxableAdjustment, TaxOpeningBalance

D = Decimal
Cat = SalaryComponent.Category
Calc = StructureLine.CalcType
NOV, DEC = date(2026, 11, 1), date(2026, 12, 1)
LATER = [date(2027, 1, 1), date(2027, 2, 1), date(2027, 3, 1)]


def rows(*items):
    return [(D(a), None if b is None else D(b), D(r)) for a, b, r in items]


NEW_SLABS = rows((0, 400000, 0), (400000, 800000, 5), (800000, 1200000, 10), (1200000, 1600000, 15),
                 (1600000, 2000000, 20), (2000000, 2400000, 25), (2400000, None, 30))
OLD_SLABS = rows((0, 250000, 0), (250000, 500000, 5), (500000, 1000000, 20), (1000000, None, 30))
SENIOR = rows((0, 300000, 0), (300000, 500000, 5), (500000, 1000000, 20), (1000000, None, 30))
SUPER = rows((0, 500000, 0), (500000, 1000000, 20), (1000000, None, 30))
SURCHARGE_NEW = rows((5000000, 10000000, 10), (10000000, 20000000, 15), (20000000, None, 25))
SURCHARGE_OLD = rows((5000000, 10000000, 10), (10000000, 20000000, 15), (20000000, 50000000, 25),
                     (50000000, None, 37))
NEW = calc.RegimeRules(D(75000), D(1200000), D(60000), True, D(4), {'general': NEW_SLABS}, SURCHARGE_NEW)
OLD = calc.RegimeRules(D(50000), D(500000), D(12500), False, D(4),
                       {'general': OLD_SLABS, 'senior': SENIOR, 'super_senior': SUPER}, SURCHARGE_OLD)
DEDUCTIONS = {'80C': calc.DeductionRule('80C', D(150000), True, False),
              '80D': calc.DeductionRule('80D', D(100000), True, False)}


def context(regime='new', **kwargs):
    rules = NEW if regime == 'new' else OLD
    return calc.TdsContext(tax_year=2026, regime=regime, age_group='general', rules=rules,
                           deduction_rules=DEDUCTIONS, **kwargs)


def december(ctx):
    """Dec 2026: Rs 1,25,000 a month, PF 1,800 and PT 200 a month, three months still to come."""
    return calc.compute_tds(ctx, DEC, D(125000), [D(125000)] * 3, LATER, D(1800), D(200))


class CalculatorTests(SimpleTestCase):
    def tax(self, income, rules=NEW, group='general'):
        return calc.annual_tax_on(D(income), rules, group)[0]

    def test_new_regime_slabs_and_cess(self):
        # 20,000 + 40,000 + 15% of 2,25,000 = 93,750; 4% cess = 3,750
        self.assertEqual(self.tax(1425000), D('97500'))

    def test_rebate_makes_tax_zero_at_the_limit(self):
        self.assertEqual(self.tax(1200000), D('0'))

    def test_marginal_relief_just_above_the_rebate_limit(self):
        # slab tax 61,500 but only 10,000 is earned above 12 lakh; plus 4% cess
        self.assertEqual(self.tax(1210000), D('10400'))

    def test_surcharge_with_marginal_relief(self):
        # tax 11,10,000 + 10% surcharge = 12,21,000, but tax at 50 lakh is 10,80,000 and only
        # 1,00,000 is earned above it, so tax + surcharge is limited to 11,80,000; 4% cess
        self.assertEqual(self.tax(5100000), D('1227200'))

    def test_old_regime_slabs(self):
        # 12,500 + 1,00,000 + 30% of 2,72,500 = 1,94,250; 4% cess = 7,770
        self.assertEqual(self.tax(1272500, OLD), D('202020'))

    def test_senior_and_super_senior_slabs(self):
        self.assertEqual(self.tax(800000, OLD, 'senior'), D('72800'))        # 10,000 + 60,000, plus cess
        self.assertEqual(self.tax(800000, OLD, 'super_senior'), D('62400'))  # 60,000, plus cess

    def test_monthly_tds_new_regime(self):
        # annual 15,00,000 - 75,000 = 14,25,000 -> tax 97,500; (97,500 - 50,000) / 4 months
        result = december(context(opening_income=D(1000000), opening_tds=D(50000)))
        self.assertEqual((result.annual_tax, result.taxable_income, result.tds),
                         (D('97500'), D('1425000'), D('11875')))

    def test_monthly_tds_old_regime_with_deductions(self):
        # 80C: 1,00,000 declared + 7,200 PF; 80D 25,000; PT 800; standard 50,000
        # taxable 15,00,000 - 50,000 - 800 - 1,07,200 - 25,000 = 13,17,000 -> tax 2,15,904
        ctx = context('old', declarations={'80C': D(100000), '80D': D(25000)},
                      opening_income=D(1000000), opening_tds=D(100000))
        result = december(ctx)
        self.assertEqual((result.taxable_income, result.annual_tax, result.tds),
                         (D('1317000'), D('215904'), D('28976')))
        self.assertEqual(result.details['chapter_via'], {'80C': D('107200'), '80D': D('25000')})

    def test_80c_is_capped_even_with_pf(self):
        result = december(context('old', declarations={'80C': D(150000)}))
        self.assertEqual(result.details['chapter_via'], {'80C': D('150000')})

    def test_bonus_in_a_later_month_raises_tds_now(self):
        # +1,00,000 in February: taxable 15,25,000 -> tax 1,13,100; (1,13,100 - 50,000) / 4
        ctx = context(adjustments={date(2027, 2, 1): D(100000)},
                      opening_income=D(1000000), opening_tds=D(50000))
        self.assertEqual(december(ctx).tds, D('15775'))

    def test_last_month_clears_the_balance(self):
        ctx = context(opening_income=D(1375000), opening_tds=D(90000))
        result = calc.compute_tds(ctx, date(2027, 3, 1), D(125000), [], [], D(1800), D(200))
        self.assertEqual(result.tds, D('7500'))  # 97,500 - 90,000

    def test_excess_tds_gives_zero_and_a_warning(self):
        result = december(context(opening_income=D(1000000), opening_tds=D(200000)))
        self.assertEqual(result.tds, D('0'))
        self.assertTrue(any('exceeds' in w for w in result.warnings))


class ProofCutoffTests(SimpleTestCase):
    def test_declared_until_december_then_verified_only(self):
        decl = InvestmentDeclaration(declared_amount=D('100000'))
        self.assertEqual(services.effective_amount(decl, DEC), D('100000'))
        self.assertEqual(services.effective_amount(decl, date(2027, 1, 1)), D('0'))   # no proof yet
        decl.verified_amount = D('80000')
        self.assertEqual(services.effective_amount(decl, date(2027, 1, 1)), D('80000'))

    def test_senior_status_uses_age_on_31_march(self):
        self.assertEqual(services.age_group(date(1967, 3, 31), 2026), 'senior')   # turns 60 on 31 Mar 2027
        self.assertEqual(services.age_group(date(1967, 4, 1), 2026), 'general')
        self.assertEqual(services.age_group(date(1947, 1, 1), 2026), 'super_senior')


class TdsRunTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_statutory_rules')
        cls.company = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        cls.branch = Branch.objects.create(company=cls.company, name='Mumbai', state='Maharashtra')
        cls.hr = User.objects.create_user('hr', password='x', company=cls.company, role=User.Role.HR)
        cls.fin = User.objects.create_user('fin', password='x', company=cls.company, role=User.Role.FINANCE)
        cls.emp_user = User.objects.create_user('emp', password='x', company=cls.company,
                                                role=User.Role.EMPLOYEE)
        cls.structure = SalaryStructure.objects.create(company=cls.company, name='Std')
        for code, cat, calc_type, value in [('BASIC', Cat.BASIC, Calc.PERCENT_OF_CTC, 50),
                                            ('HRA', Cat.HRA, Calc.PERCENT_OF_BASIC, 40),
                                            ('CONV', Cat.ALLOWANCE, Calc.FIXED, 1600),
                                            ('SPL', Cat.ALLOWANCE, Calc.BALANCE, 0)]:
            comp = SalaryComponent.objects.create(company=cls.company, code=code, name=code, category=cat)
            StructureLine.objects.create(company=cls.company, structure=cls.structure, component=comp,
                                         calc_type=calc_type, value=value)

    @classmethod
    def make_employee(cls, code, ctc, months=(DEC,)):
        employee = Employee.objects.create(
            company=cls.company, branch=cls.branch, employee_code=code, first_name=code, gender='F',
            date_of_birth=date(1990, 1, 1), date_of_joining=date(2025, 1, 1), pan='ABCDE1234F')
        EmployeeSalary.objects.create(company=cls.company, employee=employee, structure=cls.structure,
                                      annual_ctc=ctc, effective_from=date(2025, 1, 1))
        for month in months:
            MonthlyAttendance.objects.create(company=cls.company, employee=employee, month=month, lop_days=0)
        return employee

    def opening(self, employee, income, tds, through):
        return TaxOpeningBalance.objects.create(
            company=self.company, employee=employee, tax_year=2026, taxable_income=D(income),
            tds_deducted=D(tds), covers_through=through)

    def run_month(self, month):
        return calculate_run(PayrollRun.objects.create(company=self.company, month=month))

    @staticmethod
    def line(payslip, code):
        return payslip.lines.get(code=code).amount

    def test_new_regime_tds_on_the_payslip(self):
        emp = self.make_employee('E1', 1500000)
        self.opening(emp, 1000000, 50000, date(2026, 11, 1))
        slip = self.run_month(DEC).payslips.get(employee=emp)
        self.assertEqual(self.line(slip, 'TDS'), D('11875'))
        self.assertEqual(slip.net_pay, D('111125.00'))      # 1,25,000 - PF 1,800 - PT 200 - TDS 11,875
        self.assertEqual(slip.warnings, [])
        self.assertEqual(slip.tds_computation.annual_tax, D('97500'))
        self.assertEqual(slip.tds_computation.taxable_income_month, D('125000'))

    def test_old_regime_with_declarations(self):
        emp = self.make_employee('E1', 1500000)
        services.set_regime(self.company, emp, 2026, 'old')
        for category, amount in (('80C', 100000), ('80D', 25000)):
            InvestmentDeclaration.objects.create(company=self.company, employee=emp, tax_year=2026,
                                                 category=category, declared_amount=D(amount))
        self.opening(emp, 1000000, 100000, date(2026, 11, 1))
        slip = self.run_month(DEC).payslips.get(employee=emp)
        self.assertEqual(self.line(slip, 'TDS'), D('28976'))
        self.assertEqual(slip.net_pay, D('94024.00'))        # 1,25,000 - 1,800 - 200 - 28,976
        via = slip.tds_computation.details['chapter_via']
        self.assertEqual(Decimal(via['80C']), D('107200'))

    def test_missing_earlier_months_are_flagged(self):
        emp = self.make_employee('E1', 600000)               # no opening balance, no earlier payroll
        slip = self.run_month(DEC).payslips.get(employee=emp)
        self.assertTrue(any('Apr 2026' in w and 'Nov 2026' in w for w in slip.warnings), slip.warnings)

    def test_earlier_approved_month_is_counted_and_regime_locks(self):
        emp = self.make_employee('E1', 1500000, months=(NOV, DEC))
        self.opening(emp, 875000, 35000, date(2026, 10, 1))
        nov = self.run_month(NOV)
        self.assertEqual(nov.issues, [])
        # Nov: (97,500 - 35,000) / 5 months left
        self.assertEqual(self.line(nov.payslips.get(employee=emp), 'TDS'), D('12500'))
        approve_run(nov, self.fin)
        dec_slip = self.run_month(DEC).payslips.get(employee=emp)
        # Dec: (97,500 - 35,000 - 12,500) / 4 months left
        self.assertEqual(self.line(dec_slip, 'TDS'), D('12500'))
        self.assertEqual(dec_slip.warnings, [])
        with self.assertRaises(services.TaxationError):
            services.set_regime(self.company, emp, 2026, 'old')

    def test_bonus_entered_for_a_later_month(self):
        emp = self.make_employee('E1', 1500000)
        self.opening(emp, 1000000, 50000, date(2026, 11, 1))
        TaxableAdjustment.objects.create(company=self.company, employee=emp, month=date(2027, 2, 1),
                                         kind='bonus', amount=D('100000'))
        slip = self.run_month(DEC).payslips.get(employee=emp)
        self.assertEqual(self.line(slip, 'TDS'), D('15775'))
        self.assertEqual(slip.net_pay, D('107225.00'))

    def test_changing_a_tax_input_after_calculation_blocks_approval(self):
        emp = self.make_employee('E1', 1500000)
        self.opening(emp, 1000000, 50000, date(2026, 11, 1))
        run = self.run_month(DEC)
        TaxableAdjustment.objects.create(company=self.company, employee=emp, month=date(2027, 1, 1),
                                         kind='bonus', amount=D('1000'))
        with self.assertRaises(PayrollError):
            approve_run(run, self.fin)

    def test_tax_api_roles_and_company_isolation(self):
        emp = self.make_employee('E1', 600000)
        other = Company.objects.create(name='B', legal_name='B Ltd', state='Maharashtra')
        other_branch = Branch.objects.create(company=other, name='Pune', state='Maharashtra')
        stranger = Employee.objects.create(
            company=other, branch=other_branch, employee_code='X1', first_name='X', gender='M',
            date_of_birth=date(1990, 1, 1), date_of_joining=date(2025, 1, 1))
        url = '/api/tax/declarations/'
        body = {'employee': emp.id, 'tax_year': 2026, 'category': '80C', 'declared_amount': '150000'}

        self.client.force_authenticate(self.emp_user)
        self.assertEqual(self.client.post(url, body, format='json').status_code, 403)
        self.client.force_authenticate(self.fin)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, body, format='json').status_code, 403)

        self.client.force_authenticate(self.hr)
        res = self.client.post(url, body, format='json')
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(self.client.post(url, body | {'category': 'ZZZ'}, format='json').status_code, 400)
        self.assertEqual(self.client.post(url, body | {'employee': stranger.id}, format='json').status_code, 400)
        line_id = res.json()['id']
        res = self.client.post(f'{url}{line_id}/verify/', {'verified_amount': '120000'}, format='json')
        self.assertEqual((res.status_code, res.json()['verified_amount']), (200, '120000.00'))
        # a verified line cannot be changed through the plain edit endpoint
        res = self.client.patch(f'{url}{line_id}/', {'declared_amount': '100000'}, format='json')
        self.assertEqual(res.status_code, 400)