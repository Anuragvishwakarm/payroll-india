"""Any signed-in user changes their own password. Every other device is signed out."""
from django.db import transaction
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.permissions import HasCompany

from .session_control import issue_tokens
from .user_serializers import check_password


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)

    def validate_current_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('The current password is wrong.')
        return value

    def validate_new_password(self, value):
        return check_password(value, self.context['request'].user)

    def validate(self, attrs):
        if attrs['new_password'] == attrs['current_password']:
            raise serializers.ValidationError({'new_password': 'Choose a password different from the current one.'})
        return attrs


class ChangePasswordView(APIView):
    """Body: {"current_password": "...", "new_password": "..."}. Limited to a few attempts a minute.
    Every session of this user ends, including the one that called (use the server-only variant below to stay in)."""
    permission_classes = [IsAuthenticated, HasCompany]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password'

    @staticmethod
    def change(request):
        body = ChangePasswordSerializer(data=request.data, context={'request': request})
        body.is_valid(raise_exception=True)
        user = request.user
        with transaction.atomic():   # the change and its audit entry succeed or fail together
            user.set_password(body.validated_data['new_password'])
            user.save(update_fields=['password'])
            user.end_sessions()
            audit.record(request, AuditLog.Action.USER_PASSWORD_RESET,
                         employee=getattr(user, 'employee_profile', None),
                         detail=f'{user.username} changed their own password')
        return user

    def post(self, request):
        self.change(request)
        return Response({'detail': 'Password updated.'})


class ChangePasswordKeepSessionView(ChangePasswordView):
    """Same, but the caller gets new tokens so their own browser stays signed in. Under /api/auth/, so only the
    Next.js server can reach it."""

    def post(self, request):
        user = self.change(request)
        return Response({'detail': 'Password updated.', **issue_tokens(user)})