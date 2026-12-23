import calendar

from rest_framework import serializers

from apps.core.serializers import TenantSerializer

from .models import PayrollAdjustment, PayrollRun

CLOSED = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)
DEDUCTION_KINDS = (PayrollAdjustment.Kind.ADVANCE_RECOVERY, PayrollAdjustment.Kind.OTHER_DEDUCTION)


class AdjustmentSerializer(TenantSerializer):
    employee_code = serializers.CharField(source='employee.employee_code', read_only=True)
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)

    class Meta:
        model = PayrollAdjustment
        fields = ['id', 'company', 'employee', 'employee_code', 'employee_name', 'month', 'kind', 'amount',
                  'is_taxable', 'note']

    def validate_month(self, value):
        if value.day != 1:
            raise serializers.ValidationError('Use the first day of the month, like 2026-12-01.')
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)   # company checks of related fields
        instance = self.instance
        employee = attrs.get('employee', getattr(instance, 'employee', None))
        month = attrs.get('month', getattr(instance, 'month', None))
        kind = attrs.get('kind', getattr(instance, 'kind', None))
        if instance is not None and (employee.pk != instance.employee_id or month != instance.month):
            raise serializers.ValidationError('The employee and month cannot be changed. Delete the line and add a new one.')
        company = self.context['request'].user.company
        if PayrollRun.objects.filter(company=company, month=month, status__in=CLOSED).exists():
            raise serializers.ValidationError('Payroll for this month is already approved. Reopen the run first.')
        month_end = month.replace(day=calendar.monthrange(month.year, month.month)[1])
        if employee.date_of_joining > month_end or (employee.date_of_exit and employee.date_of_exit < month):
            raise serializers.ValidationError({'employee': 'This employee is not employed in this month.'})
        if kind in DEDUCTION_KINDS:
            attrs['is_taxable'] = False
        elif instance is None and 'is_taxable' not in attrs:
            attrs['is_taxable'] = kind != PayrollAdjustment.Kind.REIMBURSEMENT   # type decides, HR can override
        return attrs


class BulkAdjustmentSerializer(serializers.Serializer):
    month = serializers.DateField()
    rows = serializers.ListField(child=serializers.DictField(), allow_empty=False, max_length=1000)
    allow_duplicates = serializers.BooleanField(required=False, default=False)

    def validate_month(self, value):
        if value.day != 1:
            raise serializers.ValidationError('Use the first day of the month, like 2026-12-01.')
        return value
