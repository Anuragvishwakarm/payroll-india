from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from apps.compliance.models import Regime
from apps.core.models import TenantModel
from apps.organizations.models import PAN_VALIDATOR

IFSC_VALIDATOR = RegexValidator(r'^[A-Z]{4}0[A-Z0-9]{6}$', 'Enter a valid IFSC code.')
UAN_VALIDATOR = RegexValidator(r'^\d{12}$', 'UAN must be 12 digits.')
LAST4_VALIDATOR = RegexValidator(r'^\d{4}$', 'Enter the last 4 digits only.')


class Department(TenantModel):
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['company', 'name'], name='uniq_department_name')]

    def __str__(self):
        return self.name


class Designation(TenantModel):
    name = models.CharField(max_length=100)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['company', 'name'], name='uniq_designation_name')]

    def __str__(self):
        return self.name


class Employee(TenantModel):
    class Gender(models.TextChoices):
        MALE = 'M', 'Male'
        FEMALE = 'F', 'Female'
        OTHER = 'O', 'Other'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'Active'
        ON_NOTICE = 'on_notice', 'On notice'
        EXITED = 'exited', 'Exited'

    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True,
                                on_delete=models.SET_NULL, related_name='employee_profile')
    employee_code = models.CharField(max_length=20)
    first_name = models.CharField(max_length=80)
    last_name = models.CharField(max_length=80, blank=True)
    gender = models.CharField(max_length=1, choices=Gender.choices)
    date_of_birth = models.DateField()
    date_of_joining = models.DateField()
    date_of_exit = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)

    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT, related_name='employees')
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.PROTECT)
    designation = models.ForeignKey(Designation, null=True, blank=True, on_delete=models.PROTECT)

    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=15, blank=True)

    tax_regime = models.CharField(max_length=3, choices=Regime.choices, default=Regime.NEW)
    pan = models.CharField(max_length=10, blank=True, validators=[PAN_VALIDATOR])
    aadhaar_last4 = models.CharField(max_length=4, blank=True, validators=[LAST4_VALIDATOR])
    uan = models.CharField(max_length=12, blank=True, validators=[UAN_VALIDATOR])
    pf_number = models.CharField(max_length=30, blank=True)
    esi_number = models.CharField(max_length=20, blank=True)

    pf_applicable = models.BooleanField(default=True)
    esi_applicable = models.BooleanField(default=True)
    pt_applicable = models.BooleanField(default=True)
    pf_on_full_wages = models.BooleanField(default=False)  # contribute above the PF ceiling

    bank_name = models.CharField(max_length=100, blank=True)
    account_number = models.CharField(max_length=24, blank=True)
    ifsc = models.CharField(max_length=11, blank=True, validators=[IFSC_VALIDATOR])

    class Meta:
        ordering = ['employee_code']
        constraints = [models.UniqueConstraint(fields=['company', 'employee_code'], name='uniq_employee_code')]

    @property
    def full_name(self):
        return f'{self.first_name} {self.last_name}'.strip()

    @property
    def work_state(self):
        return self.branch.state  # drives Professional Tax and LWF

    def __str__(self):
        return f'{self.employee_code} {self.full_name}'