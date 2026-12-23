from datetime import date
from decimal import Decimal

from rest_framework import serializers

from apps.core.serializers import TenantSerializer

from . import lwf
from .models import LWFRule


class LWFRuleSerializer(TenantSerializer):
    months = serializers.ListField(child=serializers.IntegerField(min_value=1, max_value=12), allow_empty=False)

    class Meta:
        model = LWFRule
        fields = ['id', 'company', 'state', 'employee_amount', 'employer_amount', 'months', 'wage_above',
                  'wage_up_to', 'effective_from', 'effective_to', 'source']

    def validate_months(self, value):
        return sorted(set(value))

    def validate(self, attrs):
        attrs = super().validate(attrs)   # company checks of related fields
        instance = self.instance

        def value(name):
            return attrs.get(name, getattr(instance, name, None))

        start, end, state = value('effective_from'), value('effective_to'), value('state')
        above = value('wage_above')
        above = Decimal('0') if above is None else above
        up_to, months = value('wage_up_to'), value('months')
        employee_amount, employer_amount = value('employee_amount'), value('employer_amount')
        company_id = self.context['request'].user.company_id

        if employee_amount + employer_amount <= 0:
            raise serializers.ValidationError({'employee_amount': 'Enter an employee or an employer amount.'})
        if end and end < start:
            raise serializers.ValidationError({'effective_to': 'The end date is before the start date.'})
        if up_to is not None and up_to <= above:
            raise serializers.ValidationError({'wage_up_to': 'The upper wage limit must be above the lower limit.'})

        same = LWFRule.objects.filter(company_id=company_id, state=state, wage_above=above)
        if instance is not None:
            same = same.exclude(pk=instance.pk)
        for other in same:
            if other.effective_from <= (end or date.max) and (other.effective_to is None or other.effective_to >= start):
                raise serializers.ValidationError(
                    'A rule for this state and wage band already covers these dates. End it first, then add the new one.')

        checks = [(start, end, months)]
        if instance is not None:
            checks.append((instance.effective_from, instance.effective_to, instance.months))
        for check_start, check_end, check_months in checks:
            hit = lwf.closed_months(company_id, check_start, check_end, check_months)
            if hit:
                raise serializers.ValidationError(
                    f'Payroll for {hit[0]:%B %Y} is already approved. Choose a later start date, or reopen that run.')
        return attrs
