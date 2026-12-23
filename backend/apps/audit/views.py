from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.viewsets import ReadOnlyModelViewSet

from apps.accounts.models import User
from apps.core.mixins import TenantQuerysetMixin
from apps.core.paging import OptionalPageNumberPagination, search
from apps.core.permissions import HasCompany

from .models import AuditLog
from .serializers import AuditLogSerializer


class IsCompanyAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.role == User.Role.COMPANY_ADMIN


class AuditLogViewSet(TenantQuerysetMixin, ReadOnlyModelViewSet):
    queryset = AuditLog.objects.all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAuthenticated, HasCompany, IsCompanyAdmin]
    pagination_class = OptionalPageNumberPagination

    def get_queryset(self):
        qs = super().get_queryset()
        for param, field in (('action', 'action'), ('run', 'run_ref'), ('user', 'user_id')):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        qs = search(qs, self.request.query_params.get('search'),
                    ('username', 'employee_code', 'detail', 'file_name', 'sha256'))
        return qs.order_by('-created_at', '-id')