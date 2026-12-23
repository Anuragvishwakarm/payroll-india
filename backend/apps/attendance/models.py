import calendar

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from apps.core.models import TenantModel


class LeaveType(TenantModel):
    code = models.CharField(max_length=10)
    name = models.CharField(max_length=60)
    is_paid = models.BooleanField(default=True)
    annual_quota = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    carry_forward_limit = models.DecimalField(max_digits=5, decimal_places=1, default=0)  # 0 = no carry forward
    is_active = models.BooleanField(default=True)
    is_encashable = models.BooleanField(default=False)  # unused balance is paid out at exit

    class Meta:
        constraints = [models.UniqueConstraint(fields=['company', 'code'], name='uniq_leave_type_code')]

    def __str__(self):
        return self.code


class LeaveBalance(TenantModel):
    employee = models.ForeignKey('employees.Employee', on_delete=models.CASCADE, related_name='leave_balances')
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    leave_year = models.PositiveSmallIntegerField()  # start year of the April-March year
    opening = models.DecimalField(max_digits=6, decimal_places=1, default=0)
    credited = models.DecimalField(max_digits=6, decimal_places=1, default=0)
    used = models.DecimalField(max_digits=6, decimal_places=1, default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['employee', 'leave_type', 'leave_year'], name='uniq_leave_balance'),
        ]

    @property
    def available(self):
        return self.opening + self.credited - self.used


class LeaveRequest(TenantModel):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'
        CANCELLED = 'cancelled', 'Cancelled'

    employee = models.ForeignKey('employees.Employee', on_delete=models.CASCADE, related_name='leave_requests')
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    from_date = models.DateField()
    to_date = models.DateField()
    days = models.DecimalField(max_digits=4, decimal_places=1)
    reason = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name='+')
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ['-from_date', '-id']


class MonthlyAttendance(TenantModel):
    """The payroll input for one employee and one month."""
    employee = models.ForeignKey('employees.Employee', on_delete=models.CASCADE, related_name='monthly_attendance')
    month = models.DateField()  # always the 1st of the month
    month_days = models.PositiveSmallIntegerField(editable=False)  # calendar days, set on save
    lop_days = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    overtime_hours = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    remarks = models.CharField(max_length=255, blank=True)
    is_locked = models.BooleanField(default=False)

    class Meta:
        ordering = ['-month', 'employee__employee_code']
        constraints = [
            models.UniqueConstraint(fields=['employee', 'month'], name='uniq_attendance_month'),
            models.CheckConstraint(
                condition=Q(lop_days__gte=0) & Q(lop_days__lte=F('month_days')),
                name='attendance_lop_within_month'),
        ]

    @property
    def paid_days(self):
        return self.month_days - self.lop_days

    def save(self, *args, **kwargs):
        self.month_days = calendar.monthrange(self.month.year, self.month.month)[1]
        super().save(*args, **kwargs)


class Holiday(TenantModel):
    """A day off for the whole company, or for one branch when a branch is set."""
    date = models.DateField()
    name = models.CharField(max_length=100)
    branch = models.ForeignKey('organizations.Branch', null=True, blank=True, on_delete=models.CASCADE,
                               related_name='holidays')

    class Meta:
        ordering = ['date', 'id']
        constraints = [
            models.UniqueConstraint(fields=['company', 'date'], condition=Q(branch__isnull=True),
                                    name='uniq_holiday_company_date'),
            models.UniqueConstraint(fields=['company', 'date', 'branch'], condition=Q(branch__isnull=False),
                                    name='uniq_holiday_branch_date'),
        ]

    def __str__(self):
        return f'{self.date} {self.name}'
