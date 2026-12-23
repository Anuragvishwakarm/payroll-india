from django.db import models

from apps.core.models import TenantModel


class SalaryComponent(TenantModel):
    class Category(models.TextChoices):
        BASIC = 'basic', 'Basic'
        DA = 'da', 'Dearness allowance'
        HRA = 'hra', 'HRA'
        ALLOWANCE = 'allowance', 'Allowance'
        OTHER = 'other', 'Other earning'

    code = models.CharField(max_length=20)
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=10, choices=Category.choices)
    is_taxable = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['company', 'code'], name='uniq_component_code')]

    @property
    def is_wage(self):
        """Basic and DA count as 'wages' under the labour codes."""
        return self.category in (self.Category.BASIC, self.Category.DA)

    def __str__(self):
        return f'{self.code} - {self.name}'


class SalaryStructure(TenantModel):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['company', 'name'], name='uniq_structure_name')]

    def __str__(self):
        return self.name


class StructureLine(TenantModel):
    class CalcType(models.TextChoices):
        FIXED = 'fixed', 'Fixed monthly amount'
        PERCENT_OF_CTC = 'percent_of_ctc', '% of monthly CTC'
        PERCENT_OF_BASIC = 'percent_of_basic', '% of basic'
        BALANCE = 'balance', 'Balance of CTC'

    structure = models.ForeignKey(SalaryStructure, on_delete=models.CASCADE, related_name='lines')
    component = models.ForeignKey(SalaryComponent, on_delete=models.PROTECT)
    calc_type = models.CharField(max_length=20, choices=CalcType.choices)
    value = models.DecimalField(max_digits=12, decimal_places=2, default=0)  # rupees or percent
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['order', 'id']
        constraints = [models.UniqueConstraint(fields=['structure', 'component'], name='uniq_structure_component')]


class EmployeeSalary(TenantModel):
    """One row per salary revision. Never edited; a revision is a new row."""
    employee = models.ForeignKey('employees.Employee', on_delete=models.PROTECT, related_name='salary_revisions')
    structure = models.ForeignKey(SalaryStructure, on_delete=models.PROTECT)
    annual_ctc = models.DecimalField(max_digits=12, decimal_places=2)
    effective_from = models.DateField()

    class Meta:
        ordering = ['-effective_from']
        constraints = [models.UniqueConstraint(fields=['employee', 'effective_from'], name='uniq_salary_revision')]