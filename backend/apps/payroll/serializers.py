from django.db.models import Count, Sum
from rest_framework import serializers

from apps.core.serializers import TenantSerializer

from .models import PayrollRun, Payslip, PayslipLine


class PayslipLineSerializer(serializers.ModelSerializer):
    class Meta:
        model = PayslipLine
        fields = ['kind', 'code', 'name', 'amount', 'note']


class PayslipSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source='employee.employee_code', read_only=True)
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    month = serializers.DateField(source='run.month', read_only=True)
    lines = PayslipLineSerializer(many=True, read_only=True)

    class Meta:
        model = Payslip
        fields = ['id', 'run', 'month', 'employee', 'employee_code', 'employee_name', 'month_days',
                  'paid_days', 'lop_days', 'gross_earnings', 'total_deductions', 'net_pay',
                  'employer_contributions', 'warnings', 'lines']


class PayrollRunSerializer(TenantSerializer):
    totals = serializers.SerializerMethodField()

    class Meta:
        model = PayrollRun
        fields = ['id', 'company', 'month', 'status', 'issues', 'calculated_at', 'approved_at',
                  'locked_at', 'totals']
        read_only_fields = ['status', 'issues', 'calculated_at', 'approved_at', 'locked_at']

    def validate_month(self, value):
        if value.day != 1:
            raise serializers.ValidationError('Use the first day of the month, like 2026-12-01.')
        return value

    def get_totals(self, obj):
        return obj.payslips.aggregate(
            payslips=Count('id'), gross=Sum('gross_earnings'), deductions=Sum('total_deductions'),
            net=Sum('net_pay'), employer_contributions=Sum('employer_contributions'))