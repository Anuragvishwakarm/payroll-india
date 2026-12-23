from rest_framework import serializers

from .models import Settlement, SettlementItem, SettlementLine

EDITABLE = (Settlement.Status.DRAFT, Settlement.Status.CALCULATED)


class LineSerializer(serializers.ModelSerializer):
    class Meta:
        model = SettlementLine
        fields = ['kind', 'code', 'name', 'amount', 'taxable_amount', 'note']


class ItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = SettlementItem
        fields = ['id', 'settlement', 'kind', 'name', 'amount', 'is_taxable', 'note']

    def validate_settlement(self, settlement):
        if settlement.company_id != self.context['request'].user.company_id:
            raise serializers.ValidationError('Settlement not found in your company.')
        if settlement.status not in EDITABLE:
            raise serializers.ValidationError('This settlement is already approved.')
        return settlement


class SettlementSerializer(serializers.ModelSerializer):
    employee_code = serializers.CharField(source='employee.employee_code', read_only=True)
    employee_name = serializers.CharField(source='employee.full_name', read_only=True)
    items = ItemSerializer(many=True, read_only=True)
    lines = LineSerializer(many=True, read_only=True)

    class Meta:
        model = Settlement
        fields = ['id', 'employee', 'employee_code', 'employee_name', 'exit_reason', 'notice_days_required',
                  'notice_days_served', 'notice_waived', 'waiver_note', 'leave_days_cap',
                  'leave_days_override', 'gratuity_override', 'bonus_override', 'status', 'exit_date', 'final_month',
                  'gross_earnings', 'total_deductions', 'net_payable', 'taxable_total', 'warnings',
                  'details', 'calculated_at', 'approved_at', 'locked_at', 'items', 'lines']
        read_only_fields = ['notice_waived', 'waiver_note', 'status', 'exit_date', 'final_month',
                            'gross_earnings', 'total_deductions', 'net_payable', 'taxable_total', 'warnings',
                            'details', 'calculated_at', 'approved_at', 'locked_at']

    def validate_employee(self, employee):
        user = self.context['request'].user
        if employee.company_id != user.company_id:
            raise serializers.ValidationError('Employee not found in your company.')
        if self.instance is not None:
            if employee.pk != self.instance.employee_id:
                raise serializers.ValidationError('The employee cannot be changed.')
        elif Settlement.objects.filter(company=user.company, employee=employee).exists():
            raise serializers.ValidationError('A settlement already exists for this employee.')
        return employee
