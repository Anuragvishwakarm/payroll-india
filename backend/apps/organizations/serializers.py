from rest_framework import serializers

from .models import Branch, Company


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ['id', 'name', 'legal_name', 'pan', 'tan', 'pf_code', 'esi_code',
                  'state', 'address', 'overtime_multiplier', 'loan_max_amount', 'advance_max_amount',
                  'loan_max_emi_percent', 'loan_one_at_a_time', 'notify_payslip', 'notify_leave',
                  'notify_approval', 'is_active']
        read_only_fields = ['is_active']  # switched off by the platform operator, not by the company's own users


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ['id', 'name', 'state', 'pt_registration_number', 'weekly_offs', 'address', 'is_active']

    def validate_weekly_offs(self, value):
        if not isinstance(value, list) or any(
                isinstance(d, bool) or not isinstance(d, int) or d < 0 or d > 6 for d in value):
            raise serializers.ValidationError('Use weekdays 0 (Monday) to 6 (Sunday).')
        if len(set(value)) != len(value):
            raise serializers.ValidationError('Each weekday can be listed only once.')
        if len(value) > 6:
            raise serializers.ValidationError('Keep at least one working day in the week.')
        return sorted(value)

    def validate_name(self, value):
        company = self.context['request'].user.company
        qs = Branch.objects.filter(company=company, name__iexact=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('A branch with this name already exists.')
        return value
