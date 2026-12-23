from datetime import date
from decimal import Decimal

from rest_framework import serializers

from apps.core.serializers import TenantSerializer

from . import bonus
from .models import BonusLine, BonusRun

ZERO = Decimal('0')


class BonusLineSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source='employee.employee_code', read_only=True)
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)

    class Meta:
        model = BonusLine
        fields = ['id', 'employee', 'employee_code', 'employee_name', 'months_counted', 'paid_days', 'wage_base',
                  'calculated_amount', 'amount', 'included', 'reason']


class BonusRunSerializer(TenantSerializer):
    fy_label = serializers.SerializerMethodField()
    line_count = serializers.SerializerMethodField()
    payable_count = serializers.SerializerMethodField()
    total_amount = serializers.SerializerMethodField()

    class Meta:
        model = BonusRun
        fields = ['id', 'company', 'fy_start', 'fy_label', 'pay_month', 'rate', 'wage_ceiling', 'eligibility_limit',
                  'min_days', 'status', 'calculated_at', 'posted_at', 'line_count', 'payable_count', 'total_amount']
        read_only_fields = ['status', 'calculated_at', 'posted_at']

    def get_fy_label(self, obj):
        return bonus.fy_label(obj.fy_start)

    def get_line_count(self, obj):
        return getattr(obj, 'line_count', 0)

    def get_payable_count(self, obj):
        return getattr(obj, 'payable_count', 0)

    def get_total_amount(self, obj):
        return f"{(getattr(obj, 'total_amount', None) or ZERO):.2f}"

    def validate_fy_start(self, value):
        if not 2020 <= value <= 2100:
            raise serializers.ValidationError('Enter the year the financial year starts in, like 2026.')
        return value

    def validate_pay_month(self, value):
        if value.day != 1:
            raise serializers.ValidationError('Use the first day of the month, like 2027-04-01.')
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)   # company checks of related fields
        company = self.context['request'].user.company
        if BonusRun.objects.filter(company=company, fy_start=attrs['fy_start']).exists():
            raise serializers.ValidationError(
                {'fy_start': f"A bonus run for FY {bonus.fy_label(attrs['fy_start'])} already exists."})
        if attrs['pay_month'] < date(attrs['fy_start'], 4, 1):
            raise serializers.ValidationError({'pay_month': 'The payment month cannot be before the financial year starts.'})
        try:
            bonus.check_pay_month(company.pk, attrs['pay_month'])
        except bonus.BonusError as exc:
            raise serializers.ValidationError({'pay_month': str(exc)})
        return attrs


class BonusRunDetailSerializer(BonusRunSerializer):
    lines = BonusLineSerializer(many=True, read_only=True)

    class Meta(BonusRunSerializer.Meta):
        fields = BonusRunSerializer.Meta.fields + ['lines']