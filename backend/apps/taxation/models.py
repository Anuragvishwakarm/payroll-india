from decimal import Decimal
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.conf import settings
from apps.compliance.models import Regime
from apps.core.models import TenantModel

MONEY = dict(max_digits=12, decimal_places=2)
NOT_NEGATIVE = [MinValueValidator(0)]


def tax_year_field():
    return models.PositiveSmallIntegerField(
        validators=[MinValueValidator(2025), MaxValueValidator(2100)],
        help_text='Year the tax year starts in: 2026 means April 2026 to March 2027')


class RegimeChoice(TenantModel):
    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='regime_choices')
    tax_year = tax_year_field()
    regime = models.CharField(max_length=3, choices=Regime.choices)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['employee', 'tax_year'], name='uniq_regime_choice')]


class InvestmentDeclaration(TenantModel):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        VERIFIED = 'verified', 'Verified'
        REJECTED = 'rejected', 'Rejected'

    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='declarations')
    tax_year = tax_year_field()
    category = models.CharField(max_length=20)  # a TaxDeductionRule code
    declared_amount = models.DecimalField(validators=NOT_NEGATIVE, **MONEY)
    verified_amount = models.DecimalField(null=True, blank=True, validators=NOT_NEGATIVE, **MONEY)  # after proof
    remarks = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    verifier_note = models.CharField(max_length=255, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name='+')
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['employee', 'tax_year', 'category'],
                                               name='uniq_declaration')]
class TaxOpeningBalance(TenantModel):
    """Taxable income and TDS before this system's payroll: a previous employer or earlier months."""
    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='tax_openings')
    tax_year = tax_year_field()
    taxable_income = models.DecimalField(default=0, validators=NOT_NEGATIVE, **MONEY)
    tds_deducted = models.DecimalField(default=0, validators=NOT_NEGATIVE, **MONEY)
    pf_paid = models.DecimalField(default=0, validators=NOT_NEGATIVE, **MONEY)   # counts towards 80C
    pt_paid = models.DecimalField(default=0, validators=NOT_NEGATIVE, **MONEY)
    covers_through = models.DateField(null=True, blank=True, help_text='First day of the last month covered')
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['employee', 'tax_year'], name='uniq_tax_opening')]


class TaxableAdjustment(TenantModel):
    """One-off taxable income (bonus, arrears, perquisite). Not yet an earning line on the payslip."""
    class Kind(models.TextChoices):
        BONUS = 'bonus', 'Bonus'
        ARREARS = 'arrears', 'Arrears'
        PERQUISITE = 'perquisite', 'Perquisite'
        OTHER = 'other', 'Other'

    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='tax_adjustments')
    month = models.DateField()  # first day of the month it is taxed in
    kind = models.CharField(max_length=12, choices=Kind.choices)
    amount = models.DecimalField(validators=[MinValueValidator(Decimal('0.01'))], **MONEY)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['month']


class TdsComputation(TenantModel):
    """Snapshot of how one payslip's TDS was worked out."""
    payslip = models.OneToOneField('payroll.Payslip', on_delete=models.CASCADE, related_name='tds_computation')
    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='tds_computations')
    tax_year = models.PositiveSmallIntegerField()
    month = models.DateField()
    regime = models.CharField(max_length=3, choices=Regime.choices)
    taxable_income_month = models.DecimalField(**MONEY)   # taxable pay counted for this month
    taxable_income_annual = models.DecimalField(**MONEY)  # projected taxable income of the year
    annual_tax = models.DecimalField(**MONEY)
    tds_amount = models.DecimalField(**MONEY)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['-month']
        indexes = [models.Index(fields=['employee', 'tax_year', 'month'])]