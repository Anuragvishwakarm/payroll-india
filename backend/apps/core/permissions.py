from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import User


class HasCompany(BasePermission):
    message = 'Your user is not linked to a company.'

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.company_id)


class CanManage(BasePermission):
    """Any company user can read; only company admin and HR can write."""

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in (User.Role.COMPANY_ADMIN, User.Role.HR)

class NotEmployeeRole(BasePermission):
    """Blocks plain employees from admin-side data."""

    def has_permission(self, request, view):
        return request.user.role != User.Role.EMPLOYEE