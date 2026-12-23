from decimal import Decimal

from rest_framework import serializers

from apps.core.serializers import TenantSerializer

from . import loans
from .models import Loan, LoanInstallment

ZERO = Decimal('0')


class InstallmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoanInstallment
        fields = ['id', 'month', 'amount', 'status', 'skip_reason']


class LoanSerializer(TenantSerializer):
    employee_code = serializers.CharField(source='employee.employee_code', read_only=True)
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    schedule = InstallmentSerializer(many=True, read_only=True)
    emi = serializers.SerializerMethodField()
    outstanding = serializers.SerializerMethodField()
    recovered = serializers.SerializerMethodField()

    class Meta:
        model = Loan
        fields = ['id', 'company', 'employee', 'employee_code', 'employee_name', 'kind', 'principal',
                  'installments', 'start_month', 'purpose', 'status', 'approved_at', 'closed_at', 'close_note',
                  'emi', 'outstanding', 'recovered', 'schedule']
        read_only_fields = ['status', 'approved_at', 'closed_at', 'close_note']

    def get_emi(self, obj):
        return f'{loans.split_emis(obj.principal, obj.installments)[0]:.2f}'

    def _sum(self, obj, status):
        return sum((i.amount for i in obj.schedule.all() if i.status == status), ZERO)

    def get_outstanding(self, obj):
        return f'{self._sum(obj, LoanInstallment.Status.SCHEDULED):.2f}'

    def get_recovered(self, obj):
        return f'{self._sum(obj, LoanInstallment.Status.DEDUCTED):.2f}'

    def validate_start_month(self, value):
        if value.day != 1:
            raise serializers.ValidationError('Use the first day of the month, like 2026-12-01.')
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)   # company checks of related fields
        instance = self.instance

        def value(name):
            return attrs.get(name, getattr(instance, name, None))

        employee, principal, count, start = value('employee'), value('principal'), value('installments'), value('start_month')
        if min(loans.split_emis(principal, count)) < Decimal('0.01'):
            raise serializers.ValidationError({'installments': 'Too many EMIs for this amount.'})
        if employee.date_of_exit and employee.date_of_exit < start:
            raise serializers.ValidationError({'start_month': 'The employee leaves before the first EMI.'})
        try:
            loans.check_employee(employee)
            loans.check_open(self.context['request'].user.company_id, start)
        except loans.LoanError as exc:
            raise serializers.ValidationError(str(exc))
        problems = loans.policy_problems(
            self.context['request'].user.company, employee, value('kind'), principal, count,
            exclude_id=instance.pk if instance else None)
        if problems:
            raise serializers.ValidationError(problems)
        return attrs