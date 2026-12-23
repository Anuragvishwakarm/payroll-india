from datetime import date
from decimal import Decimal as D

from django.core.management.base import BaseCommand

from apps.compliance.models import (ESIRule, IncomeTaxRegimeRule, IncomeTaxSlab, LabourCodeRule, SettlementRule, PFRule,
                                    ProfessionalTaxSlab, SurchargeSlab, TaxDeductionRule)

TAX_START = date(2025, 4, 1)   # FY 2025-26; slabs carried unchanged into TY 2026-27
TY_START = date(2026, 4, 1)    # tax year 2026-27 (Income-tax Act, 2025)
PT_START = date(2023, 4, 1)    # Maharashtra women's exemption started 1 April 2023

NEW_SLABS = [(0, 400000, 0), (400000, 800000, 5), (800000, 1200000, 10),
             (1200000, 1600000, 15), (1600000, 2000000, 20), (2000000, 2400000, 25),
             (2400000, None, 30)]
OLD_SLABS = [(0, 250000, 0), (250000, 500000, 5), (500000, 1000000, 20), (1000000, None, 30)]

SENIOR_SLABS = {   # old regime only; the new regime has no age-based slabs
    'senior': [(0, 300000, 0), (300000, 500000, 5), (500000, 1000000, 20), (1000000, None, 30)],
    'super_senior': [(0, 500000, 0), (500000, 1000000, 20), (1000000, None, 30)],
}
_SURCHARGE = [(5000000, 10000000, 10), (10000000, 20000000, 15)]
SURCHARGE = {
    'new': _SURCHARGE + [(20000000, None, 25)],
    'old': _SURCHARGE + [(20000000, 50000000, 25), (50000000, None, 37)],
}
# code, name, annual limit, old regime, new regime
DEDUCTIONS = [
    ('80C', 'Section 80C (PPF, ELSS, insurance, tuition; employee PF is added automatically)', 150000, True, False),
    ('80CCD1B', 'NPS own contribution (additional)', 50000, True, False),
    ('80D', 'Medical insurance: self, family and parents combined', 100000, True, False),
    ('HOME_LOAN', 'Home loan interest, self-occupied house', 200000, True, False),
    ('80E', 'Education loan interest', None, True, False),
    ('HRA', 'HRA exemption (amount worked out by HR)', None, True, False),
]

# state, gender, above, up_to, monthly, february
MAHARASHTRA_PT = [
    ('M', 0, 7500, 0, None), ('M', 7500, 10000, 175, None), ('M', 10000, None, 200, 300),
    ('F', 0, 25000, 0, None), ('F', 25000, None, 200, 300),
]


class Command(BaseCommand):
    help = 'Load current statutory rules. Safe to re-run; it never edits existing rows.'

    def handle(self, *args, **options):
        PFRule.objects.get_or_create(effective_from=date(2025, 4, 1), defaults=dict(
            employee_rate=D('12'), employer_epf_rate=D('3.67'), employer_eps_rate=D('8.33'),
            edli_rate=D('0.50'), admin_rate=D('0.50'), wage_ceiling=D('15000'),
            source='EPF Scheme, 1952 (starter value; verify)'))

        ESIRule.objects.get_or_create(effective_from=date(2025, 4, 1), defaults=dict(
            employee_rate=D('0.75'), employer_rate=D('3.25'), wage_threshold=D('21000'),
            source='ESI Act, 1948 (starter value; verify)'))

        # Before the Labour Codes took effect (21 Nov 2025) the 50% wage rule did not apply: a 0% floor adds nothing back.
        LabourCodeRule.objects.get_or_create(effective_from=date(2025, 4, 1), defaults=dict(
            wage_floor_percent=D('0'),
            source='Before the Labour Codes took effect on 21 Nov 2025 the 50% rule did not apply (verify)'))

        LabourCodeRule.objects.get_or_create(effective_from=date(2025, 11, 21), defaults=dict(
            wage_floor_percent=D('50'),
            source='Code on Wages, 2019: 50% rule (starter value; verify)'))
        
        SettlementRule.objects.get_or_create(effective_from=date(2025, 4, 1), defaults=dict(
            gratuity_days=D('15'), gratuity_divisor=D('26'), gratuity_min_years=5, gratuity_round_months=6,
            gratuity_cap=D('2000000'), gratuity_exempt_limit=D('2000000'), leave_divisor=D('30'),
            leave_exempt_limit=D('2500000'), leave_exempt_months=10, notice_divisor=D('30'),
            source='Gratuity, leave encashment and notice pay (starter values; verify with CA)'))

        for regime, slabs, std, limit, rebate in (
            ('new', NEW_SLABS, 75000, 1200000, 60000),
            ('old', OLD_SLABS, 50000, 500000, 12500),
        ):
            IncomeTaxRegimeRule.objects.get_or_create(
                regime=regime, effective_from=TAX_START, defaults=dict(
                    standard_deduction=D(std), rebate_income_limit=D(limit),
                    rebate_max=D(rebate), rebate_marginal_relief=(regime == 'new'), cess_rate=D('4'),
                    source='Budget 2025 values; slabs unchanged for TY 2026-27 (verify)'))
            for above, up_to, rate in slabs:
                IncomeTaxSlab.objects.get_or_create(
                    regime=regime, age_group='general', above=D(above), effective_from=TAX_START, defaults=dict(
                        up_to=None if up_to is None else D(up_to), rate=D(rate),
                        source='Starter value; verify'))

        # Tax year 2026-27: same rates, plus marginal relief flag, senior slabs, surcharge, deduction caps
        for regime, std, limit, rebate, relief in (('new', 75000, 1200000, 60000, True),
                                                   ('old', 50000, 500000, 12500, False)):
            IncomeTaxRegimeRule.objects.get_or_create(
                regime=regime, effective_from=TY_START, defaults=dict(
                    standard_deduction=D(std), rebate_income_limit=D(limit), rebate_max=D(rebate),
                    rebate_marginal_relief=relief, cess_rate=D('4'),
                    source='Budget 2026: slabs, standard deduction and rebate unchanged for TY 2026-27 (verify)'))

        for group, slabs in SENIOR_SLABS.items():
            for above, up_to, rate in slabs:
                IncomeTaxSlab.objects.get_or_create(
                    regime='old', age_group=group, above=D(above), effective_from=TY_START,
                    defaults=dict(up_to=None if up_to is None else D(up_to), rate=D(rate),
                                  source='Senior citizen slabs, old regime (verify)'))

        for regime, tiers in SURCHARGE.items():
            for above, up_to, rate in tiers:
                SurchargeSlab.objects.get_or_create(
                    regime=regime, above=D(above), effective_from=TY_START,
                    defaults=dict(up_to=None if up_to is None else D(up_to), rate=D(rate),
                                  source='Surcharge on income above Rs 50 lakh; new regime capped at 25% (verify)'))

        for code, name, limit, old, new in DEDUCTIONS:
            TaxDeductionRule.objects.get_or_create(
                code=code, effective_from=TY_START, defaults=dict(
                    name=name, annual_limit=None if limit is None else D(limit),
                    allowed_old=old, allowed_new=new, source='Starter value; verify with CA'))

        # FY 2025-26: the same supporting rules, so payroll months before April 2026 can be calculated
        for group, slabs in SENIOR_SLABS.items():
            for above, up_to, rate in slabs:
                IncomeTaxSlab.objects.get_or_create(
                    regime='old', age_group=group, above=D(above), effective_from=TAX_START,
                    defaults=dict(up_to=None if up_to is None else D(up_to), rate=D(rate),
                                  source='Senior citizen slabs, old regime, FY 2025-26 (verify)'))

        for regime, tiers in SURCHARGE.items():
            for above, up_to, rate in tiers:
                SurchargeSlab.objects.get_or_create(
                    regime=regime, above=D(above), effective_from=TAX_START,
                    defaults=dict(up_to=None if up_to is None else D(up_to), rate=D(rate),
                                  source='Surcharge FY 2025-26: from Rs 50 lakh; new regime capped at 25% (verify)'))

        for code, name, limit, old, new in DEDUCTIONS:
            TaxDeductionRule.objects.get_or_create(
                code=code, effective_from=TAX_START, defaults=dict(
                    name=name, annual_limit=None if limit is None else D(limit),
                    allowed_old=old, allowed_new=new, source='FY 2025-26, same limits as 2026-27 (verify with CA)'))

        for gender, above, up_to, monthly, feb in MAHARASHTRA_PT:
            ProfessionalTaxSlab.objects.get_or_create(
                state='Maharashtra', gender=gender, above=D(above), effective_from=PT_START,
                defaults=dict(up_to=None if up_to is None else D(up_to),
                              monthly_amount=D(monthly),
                              february_amount=None if feb is None else D(feb),
                              source='Maharashtra State Tax on Professions Act, 1975'))

        self.stdout.write(self.style.SUCCESS('Statutory rules loaded.'))
