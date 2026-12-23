from django.db import models

from apps.core.constants import STATE_CHOICES
from apps.core.models import EffectiveDatedModel

MONEY = dict(max_digits=12, decimal_places=2)
PERCENT = dict(max_digits=5, decimal_places=2)


class PFRule(EffectiveDatedModel):
    employee_rate = models.DecimalField(**PERCENT)
    employer_epf_rate = models.DecimalField(**PERCENT)
    employer_eps_rate = models.DecimalField(**PERCENT)
    edli_rate = models.DecimalField(**PERCENT)
    admin_rate = models.DecimalField(**PERCENT)
    wage_ceiling = models.DecimalField(**MONEY)  # monthly PF wage ceiling

    class Meta:
        constraints = [models.UniqueConstraint(fields=['effective_from'], name='uniq_pf_rule_start')]


class ESIRule(EffectiveDatedModel):
    employee_rate = models.DecimalField(**PERCENT)
    employer_rate = models.DecimalField(**PERCENT)
    wage_threshold = models.DecimalField(**MONEY)  # monthly gross limit for coverage

    class Meta:
        constraints = [models.UniqueConstraint(fields=['effective_from'], name='uniq_esi_rule_start')]


class ProfessionalTaxSlab(EffectiveDatedModel):
    class Gender(models.TextChoices):
        ALL = 'A', 'All'
        MALE = 'M', 'Male'
        FEMALE = 'F', 'Female'

    state = models.CharField(max_length=50, choices=STATE_CHOICES)
    gender = models.CharField(max_length=1, choices=Gender.choices, default=Gender.ALL)
    above = models.DecimalField(**MONEY)                       # exclusive lower limit
    up_to = models.DecimalField(null=True, blank=True, **MONEY)  # inclusive upper limit; null = no limit
    monthly_amount = models.DecimalField(**MONEY)
    february_amount = models.DecimalField(null=True, blank=True, **MONEY)  # null = same as monthly

    class Meta:
        ordering = ['state', 'gender', 'above']
        constraints = [
            models.UniqueConstraint(
                fields=['state', 'gender', 'above', 'effective_from'], name='uniq_pt_slab'),
        ]


class LabourCodeRule(EffectiveDatedModel):
    wage_floor_percent = models.DecimalField(**PERCENT)  # the "50% rule"

    class Meta:
        constraints = [models.UniqueConstraint(fields=['effective_from'], name='uniq_labour_rule_start')]


class Regime(models.TextChoices):
    NEW = 'new', 'New regime'
    OLD = 'old', 'Old regime'


class AgeGroup(models.TextChoices):
    GENERAL = 'general', 'Below 60'
    SENIOR = 'senior', '60 to 79'
    SUPER_SENIOR = 'super_senior', '80 and above'


class IncomeTaxRegimeRule(EffectiveDatedModel):
    regime = models.CharField(max_length=3, choices=Regime.choices)
    standard_deduction = models.DecimalField(**MONEY)
    rebate_income_limit = models.DecimalField(**MONEY)  # rebate applies up to this taxable income
    rebate_max = models.DecimalField(**MONEY)
    rebate_marginal_relief = models.BooleanField(default=False)  # tax just above the limit never exceeds the excess
    cess_rate = models.DecimalField(**PERCENT)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['regime', 'effective_from'], name='uniq_tax_regime_rule'),
        ]


class IncomeTaxSlab(EffectiveDatedModel):
    regime = models.CharField(max_length=3, choices=Regime.choices)
    age_group = models.CharField(max_length=12, choices=AgeGroup.choices, default=AgeGroup.GENERAL)
    above = models.DecimalField(**MONEY)
    up_to = models.DecimalField(null=True, blank=True, **MONEY)
    rate = models.DecimalField(**PERCENT)  # percent on the part of income inside this band

    class Meta:
        ordering = ['regime', 'age_group', 'above']
        constraints = [
            models.UniqueConstraint(
                fields=['regime', 'age_group', 'above', 'effective_from'], name='uniq_tax_slab'),
        ]


class SurchargeSlab(EffectiveDatedModel):
    regime = models.CharField(max_length=3, choices=Regime.choices)
    above = models.DecimalField(**MONEY)  # exclusive lower limit of total income
    up_to = models.DecimalField(null=True, blank=True, **MONEY)  # inclusive; null = no limit
    rate = models.DecimalField(**PERCENT)

    class Meta:
        ordering = ['regime', 'above']
        constraints = [
            models.UniqueConstraint(fields=['regime', 'above', 'effective_from'], name='uniq_surcharge_slab'),
        ]


class TaxDeductionRule(EffectiveDatedModel):
    """A category employees can declare (80C, 80D ...) with its yearly cap."""
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=150)
    annual_limit = models.DecimalField(null=True, blank=True, **MONEY)  # null = no cap
    allowed_old = models.BooleanField(default=True)
    allowed_new = models.BooleanField(default=False)

    class Meta:
        ordering = ['code']
        constraints = [models.UniqueConstraint(fields=['code', 'effective_from'], name='uniq_deduction_rule')]

class SettlementRule(EffectiveDatedModel):
    """Full and final settlement: gratuity, leave encashment, notice pay and their tax-exemption limits."""
    gratuity_days = models.DecimalField(**MONEY)        # days of wages per year of service (15)
    gratuity_divisor = models.DecimalField(**MONEY)     # out of this many days a month (26)
    gratuity_min_years = models.PositiveSmallIntegerField()
    gratuity_round_months = models.PositiveSmallIntegerField()  # a part year of this many months or more counts as a year
    gratuity_cap = models.DecimalField(**MONEY)
    gratuity_exempt_limit = models.DecimalField(**MONEY)
    leave_divisor = models.DecimalField(**MONEY)        # daily wage = (basic + DA) / this
    leave_exempt_limit = models.DecimalField(**MONEY)
    leave_exempt_months = models.PositiveSmallIntegerField()   # exemption is also capped at this many months of wages
    notice_divisor = models.DecimalField(**MONEY)       # daily gross = monthly gross / this

    class Meta:
        constraints = [models.UniqueConstraint(fields=['effective_from'], name='uniq_settlement_rule_start')]