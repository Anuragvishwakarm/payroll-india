from rest_framework import serializers
from decimal import Decimal 
from django.utils import timezone
from apps.compliance.models import TaxDeductionRule
from apps.payroll.models import PayrollRun

from .models import (InvestmentDeclaration, RegimeChoice, TaxableAdjustment, TaxOpeningBalance,
                     TdsComputation)


class TaxSerializer(serializers.ModelSerializer):
    def validate_employee(self, employee):
        if employee.company_id != self.context['request'].user.company_id:
            raise serializers.ValidationError('Employee not found in your company.')
        return employee


class DeclarationSerializer(TaxSerializer):
    class Meta:
        model = InvestmentDeclaration
        fields = '__all__'
        read_only_fields = ('company', 'status', 'verifier_note', 'verified_by', 'verified_at', 'verified_amount')

    def validate_category(self, value):
        if not TaxDeductionRule.objects.filter(code=value).exists():
            raise serializers.ValidationError('Unknown deduction category.')
        return value

    def validate(self, attrs):
        if self.instance is not None and self.instance.status == InvestmentDeclaration.Status.VERIFIED:
            changed = [f for f in ('category', 'employee', 'tax_year', 'declared_amount')
                       if f in attrs and attrs[f] != getattr(self.instance, f)]
            if changed:
                raise serializers.ValidationError('This line is verified. Unverify it before changing it.')
        verified = attrs.get('verified_amount')
        declared = attrs.get('declared_amount', getattr(self.instance, 'declared_amount', None))
        if verified is not None and declared is not None and verified > declared:
            raise serializers.ValidationError({'verified_amount': 'Cannot be more than the declared amount.'})
        return attrs

    def _stamp(self, data):
        """Setting a verified amount directly also marks the line as verified."""
        if data.get('verified_amount') is not None:
            data.update(status=InvestmentDeclaration.Status.VERIFIED,
                        verified_by=self.context['request'].user, verified_at=timezone.now())
        return data

    def create(self, validated_data):
        return super().create(self._stamp(validated_data))

    def update(self, instance, validated_data):
        return super().update(instance, self._stamp(validated_data))


class VerifySerializer(serializers.Serializer):
    verified_amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal('0'),
                                               required=False)
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')


class RejectSerializer(serializers.Serializer):
    note = serializers.CharField(max_length=255)
    

class OpeningBalanceSerializer(TaxSerializer):
    class Meta:
        model = TaxOpeningBalance
        fields = '__all__'
        read_only_fields = ('company',)

    def validate_covers_through(self, value):
        if value is not None and value.day != 1:
            raise serializers.ValidationError('Use the first day of the month.')
        return value


class AdjustmentSerializer(TaxSerializer):
    class Meta:
        model = TaxableAdjustment
        fields = '__all__'
        read_only_fields = ('company',)

    def validate_month(self, value):
        if value.day != 1:
            raise serializers.ValidationError('Use the first day of the month.')
        closed = PayrollRun.objects.filter(company=self.context['request'].user.company, month=value,
                                           status__in=[PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED])
        if closed.exists():
            raise serializers.ValidationError('Payroll for this month is already approved.')
        return value


class RegimeChoiceSerializer(TaxSerializer):
    class Meta:
        model = RegimeChoice
        fields = '__all__'
        read_only_fields = ('company',)
        validators = []  # the view upserts instead of failing on a repeat


class ComputationSerializer(serializers.ModelSerializer):
    class Meta:
        model = TdsComputation
        fields = '__all__'
        read_only_fields = [f.name for f in TdsComputation._meta.fields]