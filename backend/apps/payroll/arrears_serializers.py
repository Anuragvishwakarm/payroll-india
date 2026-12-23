from decimal import Decimal

from rest_framework import serializers

from apps.core.serializers import TenantSerializer

from . import arrears
from .bonus import employed_in
from .models import ArrearsLine, ArrearsStatement

ZERO = Decimal('0')


class ArrearsLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = ArrearsLine
        fields = ['id', 'month', 'old_monthly', 'new_monthly', 'month_days', 'paid_days', 'calculated_amount',
                  'amount', 'included', 'reason']


class ArrearsStatementSerializer(TenantSerializer):
    employee_code = serializers.CharField(source='employee.employee_code', read_only=True)
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    effective_from = serializers.DateField(source='revision.effective_from', read_only=True)
    line_count = serializers.SerializerMethodField()
    payable_count = serializers.SerializerMethodField()
    total_amount = serializers.SerializerMethodField()

    class Meta:
        model = ArrearsStatement
        fields = ['id', 'company', 'employee', 'employee_code', 'employee_name', 'revision', 'effective_from',
                  'pay_month', 'status', 'calculated_at', 'posted_at', 'line_count', 'payable_count',
                  'total_amount']
        read_only_fields = ['employee', 'status', 'calculated_at', 'posted_at']

    def get_line_count(self, obj):
        return getattr(obj, 'line_count', 0)

    def get_payable_count(self, obj):
        return getattr(obj, 'payable_count', 0)

    def get_total_amount(self, obj):
        return f"{(getattr(obj, 'total_amount', None) or ZERO):.2f}"

    def validate_pay_month(self, value):
        if value.day != 1:
            raise serializers.ValidationError('Use the first day of the month, like 2027-01-01.')
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)   # company checks of related fields
        company = self.context['request'].user.company
        revision, pay_month = attrs['revision'], attrs['pay_month']
        if ArrearsStatement.objects.filter(company=company, revision=revision).exists():
            raise serializers.ValidationError({'revision': 'Arrears for this salary revision already exist.'})
        if arrears.previous_revision(revision) is None:
            raise serializers.ValidationError({'revision': 'This is the first salary of the employee, so there are no arrears.'})
        if pay_month <= arrears.first_of(revision.effective_from):
            raise serializers.ValidationError({'pay_month': 'The payment month must be after the month the revision starts.'})
        try:
            arrears.check_pay_month(company.pk, pay_month)
        except arrears.ArrearsError as exc:
            raise serializers.ValidationError({'pay_month': str(exc)})
        if not employed_in(revision.employee, pay_month):
            raise serializers.ValidationError({'pay_month': 'The employee is not employed in this month.'})
        attrs['employee'] = revision.employee
        return attrs


class ArrearsStatementDetailSerializer(ArrearsStatementSerializer):
    lines = ArrearsLineSerializer(many=True, read_only=True)

    class Meta(ArrearsStatementSerializer.Meta):
        fields = ArrearsStatementSerializer.Meta.fields + ['lines']