from rest_framework import serializers

from apps.core.serializers import TenantSerializer

from .models import Department, Designation, Employee


class DepartmentSerializer(TenantSerializer):
    class Meta:
        model = Department
        fields = ['id', 'company', 'name']


class DesignationSerializer(TenantSerializer):
    class Meta:
        model = Designation
        fields = ['id', 'company', 'name']


class EmployeeSerializer(TenantSerializer):
    full_name = serializers.CharField(read_only=True)
    work_state = serializers.CharField(read_only=True)

    class Meta:
        model = Employee
        read_only_fields = ['user']  # linked only from the Users screen, which is limited to the company
        fields = '__all__'