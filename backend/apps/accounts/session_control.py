"""Ending sessions, and keeping the caller's own browser signed in.

The endpoints here are under /api/auth/, which the Next.js proxy does not forward from the browser, so only the
Next.js server can call them. They return fresh tokens for the caller, which the server keeps in httpOnly cookies.
"""
from django.db import transaction
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.permissions import HasCompany

from .models import User
from .serializers import LoginSerializer


def issue_tokens(user):
    """A fresh access and refresh token carrying the user's current session number."""
    refresh = LoginSerializer.get_token(user)
    return {'access': str(refresh.access_token), 'refresh': str(refresh)}


class SessionRefreshSerializer(TokenRefreshSerializer):
    def validate(self, attrs):
        refresh = RefreshToken(attrs['refresh'])   # a bad or expired token is answered by the view as 401
        user = User.objects.filter(pk=refresh.get(api_settings.USER_ID_CLAIM), is_active=True).first()
        if user is None or refresh.get('sv', 0) != user.session_version:
            raise InvalidToken('Your session has ended. Please sign in again.')
        return super().validate(attrs)


class SessionRefreshView(TokenRefreshView):
    serializer_class = SessionRefreshSerializer


class EndOtherSessionsView(APIView):
    """Signs the caller out of every other device. The caller's own browser gets new tokens."""
    permission_classes = [IsAuthenticated, HasCompany]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password'

    def post(self, request):
        user = request.user
        with transaction.atomic():   # the change and its audit entry succeed or fail together
            user.end_sessions()
            audit.record(request, AuditLog.Action.SESSIONS_ENDED, employee=getattr(user, 'employee_profile', None),
                         detail=f'{user.username} signed out of all other devices')
        return Response({'detail': 'Other devices were signed out.', **issue_tokens(user)})