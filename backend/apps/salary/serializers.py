from rest_framework import serializers

from apps.compliance.services import RuleNotFound
from apps.core.serializers import TenantSerializer

from .models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine
from .services import analyze


class SalaryComponentSerializer(TenantSerializer):
    class Meta:
        model = SalaryComponent
        fields = ['id', 'company', 'code', 'name', 'category', 'is_taxable', 'is_active']


class StructureLineSerializer(TenantSerializer):
    class Meta:
        model = StructureLine
        fields = ['id', 'company', 'structure', 'component', 'calc_type', 'value', 'order']

    def validate_value(self, value):
        if value < 0:
            raise serializers.ValidationError('Value cannot be negative.')
        return value


class SalaryStructureSerializer(TenantSerializer):
    lines = StructureLineSerializer(many=True, read_only=True)

    class Meta:
        model = SalaryStructure
        fields = ['id', 'company', 'name', 'description', 'is_active', 'lines']


class EmployeeSalarySerializer(TenantSerializer):
    breakdown = serializers.SerializerMethodField()

    class Meta:
        model = EmployeeSalary
        fields = ['id', 'company', 'employee', 'structure', 'annual_ctc', 'effective_from', 'breakdown']

    def get_breakdown(self, obj):
        try:
            return analyze(obj.annual_ctc, obj.structure.lines.select_related('component'), obj.effective_from)
        except (ValueError, RuleNotFound) as exc:
            return {'error': str(exc)}

    def validate(self, attrs):
        attrs = super().validate(attrs)
        try:
            analyze(attrs['annual_ctc'], attrs['structure'].lines.select_related('component'),
                    attrs['effective_from'])
        except (ValueError, RuleNotFound) as exc:
            raise serializers.ValidationError(str(exc))
        return attrs