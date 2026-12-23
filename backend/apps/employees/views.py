from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from apps.accounts.models import User
from apps.core.mixins import TenantQuerysetMixin
from apps.core.paging import OptionalPageNumberPagination, search
from apps.core.permissions import CanManage, HasCompany

from .models import Department, Designation, Employee
from .serializers import DepartmentSerializer, DesignationSerializer, EmployeeSerializer

PERMISSIONS = [IsAuthenticated, HasCompany, CanManage]
SEARCH_FIELDS = ('employee_code', 'first_name', 'last_name', 'email', 'phone', 'pan', 'uan',
                 'branch__name', 'department__name', 'designation__name')


class DepartmentViewSet(TenantQuerysetMixin, ModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_classes = PERMISSIONS


class DesignationViewSet(TenantQuerysetMixin, ModelViewSet):
    queryset = Designation.objects.all()
    serializer_class = DesignationSerializer
    permission_classes = PERMISSIONS


class EmployeeViewSet(TenantQuerysetMixin, ModelViewSet):
    queryset = Employee.objects.all()
    serializer_class = EmployeeSerializer
    pagination_class = OptionalPageNumberPagination
    permission_classes = PERMISSIONS

    def get_queryset(self):
        qs = super().get_queryset().select_related('branch', 'department', 'designation')
        if self.request.user.role == User.Role.EMPLOYEE:
            qs = qs.filter(user=self.request.user)  # employees only see themselves
        params = self.request.query_params
        for param, field in (('status', 'status'), ('branch', 'branch_id'), ('department', 'department_id')):
            value = params.get(param)
            if value:
                if field.endswith('_id') and not value.isdigit():
                    return qs.none()
                qs = qs.filter(**{field: value})
        qs = search(qs, params.get('search'), SEARCH_FIELDS)
        return qs if qs.ordered else qs.order_by('employee_code', 'id')