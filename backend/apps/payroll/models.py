from decimal import Decimal
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.constants import STATE_CHOICES
from apps.core.models import TenantModel


class PayrollRun(TenantModel):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        CALCULATED = 'calculated', 'Calculated'
        APPROVED = 'approved', 'Approved'
        LOCKED = 'locked', 'Locked'

    month = models.DateField()  # first day of the month
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    issues = models.JSONField(default=list, blank=True)  # blocking problems per employee
    calculated_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-month']
        constraints = [models.UniqueConstraint(fields=['company', 'month'], name='uniq_payroll_run_month')]


class Payslip(TenantModel):
    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name='payslips')
    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='payslips')
    month_days = models.PositiveSmallIntegerField()
    paid_days = models.DecimalField(max_digits=5, decimal_places=1)
    lop_days = models.DecimalField(max_digits=4, decimal_places=1)
    gross_earnings = models.DecimalField(max_digits=12, decimal_places=2)
    total_deductions = models.DecimalField(max_digits=12, decimal_places=2)
    net_pay = models.DecimalField(max_digits=12, decimal_places=2)
    employer_contributions = models.DecimalField(max_digits=12, decimal_places=2)
    warnings = models.JSONField(default=list, blank=True)
    rule_refs = models.JSONField(default=dict, blank=True)  # which rule rows produced this payslip

    class Meta:
        ordering = ['employee__employee_code']
        constraints = [models.UniqueConstraint(fields=['run', 'employee'], name='uniq_payslip_per_run')]


class PayslipLine(TenantModel):
    class Kind(models.TextChoices):
        EARNING = 'earning', 'Earning'
        DEDUCTION = 'deduction', 'Deduction'
        EMPLOYER = 'employer', 'Employer contribution'

    payslip = models.ForeignKey(Payslip, on_delete=models.CASCADE, related_name='lines')
    kind = models.CharField(max_length=10, choices=Kind.choices)
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.CharField(max_length=255, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order']
class PayrollAdjustment(TenantModel):
    """A one-off earning or deduction for one employee in one month: bonus, arrears, overtime, a reimbursement,
    an advance recovery. It is paid or recovered in full, does not count for PF or ESI, and taxable earnings
    count towards that month's TDS."""

    class Kind(models.TextChoices):
        BONUS = 'bonus', 'Bonus'
        ARREARS = 'arrears', 'Arrears'
        OVERTIME = 'overtime', 'Overtime'
        REIMBURSEMENT = 'reimbursement', 'Reimbursement'
        OTHER_EARNING = 'other_earning', 'Other earning'
        ADVANCE_RECOVERY = 'advance_recovery', 'Advance recovery'
        OTHER_DEDUCTION = 'other_deduction', 'Other deduction'

    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='payroll_adjustments')
    month = models.DateField()  # first day of the month
    kind = models.CharField(max_length=20, choices=Kind.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    is_taxable = models.BooleanField(default=True)   # only meaningful for earnings
    note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['month', 'id']
        indexes = [models.Index(fields=['company', 'month'])]


class Loan(TenantModel):
    """A loan or salary advance recovered through payroll in equal monthly EMIs. Interest-free."""

    class Kind(models.TextChoices):
        LOAN = 'loan', 'Loan'
        ADVANCE = 'advance', 'Salary advance'

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        APPROVED = 'approved', 'Approved'
        CLOSED = 'closed', 'Closed'
        CANCELLED = 'cancelled', 'Cancelled'

    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='loans')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.LOAN)
    principal = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0.01'))])
    installments = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(120)])
    start_month = models.DateField()   # first day of the month of the first EMI
    purpose = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name='+')
    approved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    close_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['company', 'status'])]


class LoanInstallment(TenantModel):
    class Status(models.TextChoices):
        SCHEDULED = 'scheduled', 'Scheduled'
        DEDUCTED = 'deducted', 'Deducted'
        SKIPPED = 'skipped', 'Skipped'
        SETTLED = 'settled', 'Settled'

    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name='schedule')
    month = models.DateField()   # first day of the month
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    skip_reason = models.CharField(max_length=255, blank=True)
    run_ref = models.PositiveBigIntegerField(null=True, blank=True)       # plain numbers: runs can be reopened
    payslip_ref = models.PositiveBigIntegerField(null=True, blank=True)

    class Meta:
        ordering = ['month', 'id']
        constraints = [models.UniqueConstraint(fields=['loan', 'month'], name='uniq_loan_installment_month')]
        indexes = [models.Index(fields=['company', 'month', 'status'])]


class BonusRun(TenantModel):
    """A yearly statutory bonus run (Payment of Bonus Act). The rules used are stored on the run, so changing
    them later never alters a run already made."""

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        CALCULATED = 'calculated', 'Calculated'
        POSTED = 'posted', 'Posted'

    fy_start = models.PositiveSmallIntegerField()   # 2026 means April 2026 to March 2027
    pay_month = models.DateField()                  # first day of the month the bonus is paid in
    rate = models.DecimalField(max_digits=5, decimal_places=2,
                               validators=[MinValueValidator(Decimal('8.33')), MaxValueValidator(Decimal('20'))])
    wage_ceiling = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('7000'),
                                       validators=[MinValueValidator(Decimal('0.01'))])   # per month
    eligibility_limit = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('21000'),
                                            validators=[MinValueValidator(Decimal('0.01'))])   # per month
    min_days = models.PositiveSmallIntegerField(default=30, validators=[MinValueValidator(1), MaxValueValidator(366)])
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    calculated_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name='+')
    posted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-fy_start']
        constraints = [models.UniqueConstraint(fields=['company', 'fy_start'], name='uniq_bonus_run_year')]


class BonusLine(TenantModel):
    run = models.ForeignKey(BonusRun, on_delete=models.CASCADE, related_name='lines')
    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='bonus_lines')
    months_counted = models.PositiveSmallIntegerField(default=0)
    paid_days = models.DecimalField(max_digits=6, decimal_places=1, default=0)
    wage_base = models.DecimalField(max_digits=12, decimal_places=2, default=0)       # capped wages of the counted months
    calculated_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)          # what will be paid; HR may change it
    included = models.BooleanField(default=True)
    reason = models.CharField(max_length=255, blank=True)
    adjustment_ref = models.PositiveBigIntegerField(null=True, blank=True)            # the adjustment made when posted

    class Meta:
        ordering = ['employee__employee_code']
        constraints = [models.UniqueConstraint(fields=['run', 'employee'], name='uniq_bonus_line_employee')]


class LWFRule(TenantModel):
    """Labour Welfare Fund rule a company enters for one state. In the due months, an employee whose branch is in
    the state (and whose gross is inside the wage band) has the employee amount deducted and the employer amount
    recorded. With no rule for a state, nothing is deducted."""

    state = models.CharField(max_length=50, choices=STATE_CHOICES)
    employee_amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    employer_amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])
    months = models.JSONField(default=list)   # calendar months (1 to 12) in which it is deducted
    wage_above = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0'),
                                     validators=[MinValueValidator(Decimal('0'))])   # exclusive lower limit of monthly gross
    wage_up_to = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                     validators=[MinValueValidator(Decimal('0.01'))])   # inclusive upper limit; null = none
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    source = models.CharField(max_length=255, blank=True)   # notification reference

    class Meta:
        ordering = ['state', 'wage_above', '-effective_from']
        constraints = [models.UniqueConstraint(fields=['company', 'state', 'wage_above', 'effective_from'],
                                               name='uniq_lwf_rule')]
        indexes = [models.Index(fields=['company', 'state'])]


class ArrearsStatement(TenantModel):
    """Arrears owed to one employee because a salary revision was entered after the months it covers had been
    paid. HR calculates it from the approved payslips and reviews it; finance posts it as one Arrears adjustment."""

    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        CALCULATED = 'calculated', 'Calculated'
        POSTED = 'posted', 'Posted'

    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='arrears_statements')
    revision = models.ForeignKey('salary.EmployeeSalary', on_delete=models.PROTECT, related_name='arrears_statements')
    pay_month = models.DateField()   # first day of the month the arrears are paid in
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    calculated_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                  on_delete=models.SET_NULL, related_name='+')
    posted_at = models.DateTimeField(null=True, blank=True)
    adjustment_ref = models.PositiveBigIntegerField(null=True, blank=True)   # the adjustment made when posted

    class Meta:
        ordering = ['-pay_month', '-id']
        constraints = [models.UniqueConstraint(fields=['company', 'revision'], name='uniq_arrears_revision')]
        indexes = [models.Index(fields=['company', 'status'])]


class ArrearsLine(TenantModel):
    statement = models.ForeignKey(ArrearsStatement, on_delete=models.CASCADE, related_name='lines')
    month = models.DateField()   # first day of the month the arrears are for
    old_monthly = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    new_monthly = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    month_days = models.PositiveSmallIntegerField(default=0)
    paid_days = models.DecimalField(max_digits=5, decimal_places=1, default=0)   # days counted for arrears
    calculated_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)     # what will be paid; HR may lower it
    included = models.BooleanField(default=True)
    reason = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['month']
        constraints = [models.UniqueConstraint(fields=['statement', 'month'], name='uniq_arrears_line_month')]
