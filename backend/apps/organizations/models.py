from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from apps.core.constants import STATE_CHOICES
from apps.core.models import TenantModel, TimeStampedModel

PAN_VALIDATOR = RegexValidator(r'^[A-Z]{5}[0-9]{4}[A-Z]$', 'Enter a valid PAN, like ABCDE1234F.')
TAN_VALIDATOR = RegexValidator(r'^[A-Z]{4}[0-9]{5}[A-Z]$', 'Enter a valid TAN, like ABCD12345E.')


class Company(TimeStampedModel):
    name = models.CharField(max_length=120)
    legal_name = models.CharField(max_length=200)
    pan = models.CharField(max_length=10, blank=True, validators=[PAN_VALIDATOR])
    tan = models.CharField(max_length=10, blank=True, validators=[TAN_VALIDATOR])
    pf_code = models.CharField(max_length=30, blank=True)
    esi_code = models.CharField(max_length=30, blank=True)
    state = models.CharField(max_length=50, choices=STATE_CHOICES)  # registered office
    # Loan policy. Empty = no limit. Checked when a loan or advance is saved and again when it is approved.
    loan_max_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                          validators=[MinValueValidator(Decimal('0.01'))])
    advance_max_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True,
                                             validators=[MinValueValidator(Decimal('0.01'))])
    loan_max_emi_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True,
                                               validators=[MinValueValidator(Decimal('1')),
                                                           MaxValueValidator(Decimal('100'))])  # of monthly CTC
    loan_one_at_a_time = models.BooleanField(default=False)
    # Email notices. Off until the company admin switches each kind on.
    notify_payslip = models.BooleanField(default=False)
    notify_leave = models.BooleanField(default=False)
    notify_approval = models.BooleanField(default=False)
    # Overtime pay = this many times the ordinary hourly rate (basic + DA / days in the month / 8).
    overtime_multiplier = models.DecimalField(max_digits=4, decimal_places=2, default=Decimal('2.00'),
                                              validators=[MinValueValidator(Decimal('1')), MaxValueValidator(Decimal('5'))])
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = 'companies'

    def __str__(self):
        return self.name


def default_weekly_offs():
    return [6]  # Sunday


class Branch(TenantModel):
    name = models.CharField(max_length=120)
    state = models.CharField(max_length=50, choices=STATE_CHOICES)  # drives PT, LWF later
    pt_registration_number = models.CharField(max_length=30, blank=True)  # PTRC/PTEC
    weekly_offs = models.JSONField(default=default_weekly_offs, blank=True)  # weekdays off: 0 = Monday ... 6 = Sunday
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = 'branches'
        constraints = [
            models.UniqueConstraint(fields=['company', 'name'], name='unique_branch_name_per_company'),
        ]

    def __str__(self):
        return f'{self.name} ({self.company})'
