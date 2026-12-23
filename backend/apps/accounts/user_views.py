from django.db import transaction
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.permissions import HasCompany

from .models import User
from .user_serializers import SetPasswordSerializer, UserSerializer

Action = AuditLog.Action


class IsCompanyAdmin(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated and request.user.role == User.Role.COMPANY_ADMIN


class UserViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                  mixins.UpdateModelMixin, GenericViewSet):
    """Company admin only. No delete on purpose: deactivate a user instead, so history stays intact."""
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated, HasCompany, IsCompanyAdmin]

    def get_queryset(self):
        return (User.objects.filter(company_id=self.request.user.company_id)
                .select_related('employee_profile').order_by('username'))

    def perform_create(self, serializer):
        with transaction.atomic():   # the change and its audit entry succeed or fail together
            user = serializer.save(company=self.request.user.company)
            audit.record(self.request, Action.USER_CREATED, employee=getattr(user, 'employee_profile', None),
                         detail=f'{user.username} ({user.role})')

    @staticmethod
    def _snapshot(user):
        profile = getattr(user, 'employee_profile', None)
        return {'first_name': user.first_name, 'last_name': user.last_name, 'email': user.email,
                'role': user.role, 'is_active': user.is_active,
                'employee': profile.employee_code if profile else None}

    def perform_update(self, serializer):
        before = self._snapshot(serializer.instance)
        with transaction.atomic():   # the change and its audit entries succeed or fail together
            user = serializer.save()
            after = self._snapshot(user)
            if before['is_active'] and not after['is_active']:
                user.end_sessions()   # a reactivated account must not revive its old tokens
            profile = getattr(user, 'employee_profile', None)
            if before['is_active'] != after['is_active']:
                audit.record(self.request, Action.USER_ACTIVATED if after['is_active'] else Action.USER_DEACTIVATED,
                             employee=profile, detail=user.username)
            changes = []
            if before['role'] != after['role']:
                changes.append(f"role {before['role']} to {after['role']}")
            if before['employee'] != after['employee']:
                changes.append(f"employee {before['employee'] or 'none'} to {after['employee'] or 'none'}")
            if any(before[k] != after[k] for k in ('first_name', 'last_name', 'email')):
                changes.append('name or email')
            if changes:
                audit.record(self.request, Action.USER_UPDATED, employee=profile,
                             detail=f"{user.username}: " + ', '.join(changes))

    @action(detail=True, methods=['post'], url_path='set-password')
    def set_password(self, request, pk=None):
        """Body: {"password": "new password"}. Checked against the project's password rules."""
        user = self.get_object()
        body = SetPasswordSerializer(data=request.data, context={'user': user})
        body.is_valid(raise_exception=True)
        user.set_password(body.validated_data['password'])
        with transaction.atomic():
            user.save(update_fields=['password'])
            user.end_sessions()
            audit.record(request, Action.USER_PASSWORD_RESET, employee=getattr(user, 'employee_profile', None),
                         detail=user.username)
        return Response({'detail': 'Password updated.'})
