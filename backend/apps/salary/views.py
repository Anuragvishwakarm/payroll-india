from rest_framework import mixins
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import GenericViewSet, ModelViewSet

from apps.accounts.models import User
from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import CanManage, HasCompany, NotEmployeeRole

from .models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine
from .serializers import (EmployeeSalarySerializer, SalaryComponentSerializer,
                          SalaryStructureSerializer, StructureLineSerializer)

STAFF_PERMISSIONS = [IsAuthenticated, HasCompany, NotEmployeeRole, CanManage]


class SalaryComponentViewSet(TenantQuerysetMixin, ModelViewSet):
    queryset = SalaryComponent.objects.all()
    serializer_class = SalaryComponentSerializer
    permission_classes = STAFF_PERMISSIONS


class SalaryStructureViewSet(TenantQuerysetMixin, ModelViewSet):
    queryset = SalaryStructure.objects.prefetch_related('lines')
    serializer_class = SalaryStructureSerializer
    permission_classes = STAFF_PERMISSIONS


class StructureLineViewSet(TenantQuerysetMixin, ModelViewSet):
    queryset = StructureLine.objects.select_related('component')
    serializer_class = StructureLineSerializer
    permission_classes = STAFF_PERMISSIONS

    def get_queryset(self):
        qs = super().get_queryset()
        structure = self.request.query_params.get('structure')
        return qs.filter(structure_id=structure) if structure else qs


class EmployeeSalaryViewSet(TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                            mixins.RetrieveModelMixin, GenericViewSet):
    """Create and read only: salary history is never edited or deleted."""
    queryset = EmployeeSalary.objects.select_related('structure', 'employee')
    serializer_class = EmployeeSalarySerializer
    permission_classes = [IsAuthenticated, HasCompany, CanManage]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.user.role == User.Role.EMPLOYEE:
            qs = qs.filter(employee__user=self.request.user)
        employee = self.request.query_params.get('employee')
        return qs.filter(employee_id=employee) if employee else qs