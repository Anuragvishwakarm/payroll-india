from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.core.models import TenantModel

MONEY = dict(max_digits=12, decimal_places=2)
DAYS = dict(max_digits=5, decimal_places=1)
NOT_NEGATIVE = [MinValueValidator(0)]


class Settlement(TenantModel):
    """Full and final settlement of one leaving employee. The final month's salary stays in the monthly run."""

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        CALCULATED = 'calculated', 'Calculated'
        APPROVED = 'approved', 'Approved'
        LOCKED = 'locked', 'Locked'

    class ExitReason(models.TextChoices):
        RESIGNATION = 'resignation', 'Resignation'
        RETIREMENT = 'retirement', 'Retirement'
        TERMINATION = 'termination', 'Termination'
        DEATH = 'death', 'Death'
        DISABILITY = 'disability', 'Disability'

    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='settlements')
    exit_reason = models.CharField(max_length=12, choices=ExitReason.choices)

    # inputs HR can change until approval
    notice_days_required = models.DecimalField(default=0, validators=NOT_NEGATIVE, **DAYS)
    notice_days_served = models.DecimalField(default=0, validators=NOT_NEGATIVE, **DAYS)
    notice_waived = models.BooleanField(default=False)
    waiver_note = models.CharField(max_length=255, blank=True)
    leave_days_cap = models.DecimalField(null=True, blank=True, validators=NOT_NEGATIVE, **DAYS)
    leave_days_override = models.DecimalField(null=True, blank=True, validators=NOT_NEGATIVE, **DAYS)
    gratuity_override = models.DecimalField(null=True, blank=True, validators=NOT_NEGATIVE, **MONEY)
    bonus_override = models.DecimalField(null=True, blank=True, validators=NOT_NEGATIVE, **MONEY)

    # filled in by the calculation
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    exit_date = models.DateField(null=True, blank=True)
    final_month = models.DateField(null=True, blank=True)                 # first day of the exit month
    final_payslip_ref = models.PositiveBigIntegerField(null=True, blank=True)  # plain number: a run can be reopened
    gross_earnings = models.DecimalField(default=0, **MONEY)
    total_deductions = models.DecimalField(default=0, **MONEY)
    net_payable = models.DecimalField(default=0, **MONEY)                 # negative = recoverable from the employee
    taxable_total = models.DecimalField(default=0, **MONEY)
    warnings = models.JSONField(default=list, blank=True)
    details = models.JSONField(default=dict, blank=True)
    rule_refs = models.JSONField(default=dict, blank=True)
    calculated_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [models.UniqueConstraint(fields=['company', 'employee'], name='uniq_settlement_employee')]


class SettlementItem(TenantModel):
    """A manual earning or deduction typed in by HR (an exit bonus, a laptop recovery)."""

    class Kind(models.TextChoices):
        EARNING = 'earning', 'Earning'
        DEDUCTION = 'deduction', 'Deduction'

    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name='items')
    kind = models.CharField(max_length=10, choices=Kind.choices)
    name = models.CharField(max_length=100)
    amount = models.DecimalField(validators=[MinValueValidator(Decimal('0.01'))], **MONEY)
    is_taxable = models.BooleanField(default=True)   # only meaningful for earnings
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['id']


class SettlementLine(TenantModel):
    """The calculated result, one row per earning or deduction."""

    settlement = models.ForeignKey(Settlement, on_delete=models.CASCADE, related_name='lines')
    kind = models.CharField(max_length=10, choices=SettlementItem.Kind.choices)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)
    amount = models.DecimalField(**MONEY)
    taxable_amount = models.DecimalField(default=0, **MONEY)
    note = models.CharField(max_length=255, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order']
