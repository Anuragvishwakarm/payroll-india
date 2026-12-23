"""Password reset by email.

Request: the person types a username or an email. If an active company user matches and has an email on file,
a link is sent. The answer is always the same, so nobody can learn which usernames or emails exist.
Confirm: the link carries the user id and Django's signed token. The token lives PASSWORD_RESET_TIMEOUT seconds
and stops working as soon as the password changes or the user signs in, so a link works only once.
Emails are written in the language of the request (English, Hindi or Marathi).
"""
import logging
from datetime import timedelta
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.i18n import lang_of, tr

from .models import User
from .throttles import ResetConfirmThrottle, ResetRequestThrottle
from .user_serializers import check_password

log = logging.getLogger(__name__)
Action = AuditLog.Action

COOLDOWN = timedelta(minutes=2)   # one link per account per 2 minutes
MAX_MATCHES = 3                   # accounts that can be reached from one typed name or email
SENT_TEXT = 'If an account matches, a reset link has been sent to its email address.'
INVALID_TEXT = 'This reset link is invalid or has expired. Please request a new one.'


class ResetRequestSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=254)


class ResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=40)
    token = serializers.CharField(max_length=100)
    password = serializers.CharField(write_only=True, trim_whitespace=False, max_length=128)


def _audit(request, user, action, detail):
    """The requests are anonymous, so the entry is written as the account being reset."""
    stand_in = SimpleNamespace(user=user, META=request.META)
    audit.record(stand_in, action, employee=getattr(user, 'employee_profile', None), detail=detail)


def _matches(identifier):
    return list(
        User.objects.filter(Q(username__iexact=identifier) | Q(email__iexact=identifier),
                            is_active=True, company__isnull=False)
        .exclude(email='').select_related('company').order_by('id')[:MAX_MATCHES])


def _send(user, lang, subject, lines):
    name = user.get_full_name() or user.username
    body = tr('Hello {name},', lang, name=name) + '\n\n' + '\n'.join(lines) + '\n\nPayroll'
    send_mail(tr(subject, lang), body, None, [user.email])


def _link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?uid={uid}&token={token}"


def _user_from_uid(uid):
    try:
        pk = int(urlsafe_base64_decode(uid).decode())
    except (TypeError, ValueError, OverflowError):
        return None
    return User.objects.filter(pk=pk, is_active=True, company__isnull=False).first()


class ResetRequestView(APIView):
    """Body: {"identifier": "username or email"}. Always answers 200 with the same text."""
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ResetRequestThrottle]

    def post(self, request):
        body = ResetRequestSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        for user in _matches(body.validated_data['identifier'].strip()):
            try:
                self._send_link(request, user)
            except Exception:   # never show the person whether this account exists or why mail failed
                log.exception('password reset link failed for user id %s', user.pk)
        return Response({'detail': SENT_TEXT})

    @staticmethod
    def _send_link(request, user):
        since = timezone.now() - COOLDOWN
        if AuditLog.objects.filter(user=user, action=Action.PASSWORD_RESET_REQUESTED, created_at__gte=since).exists():
            return
        _audit(request, user, Action.PASSWORD_RESET_REQUESTED, f'{user.username}: reset link requested')
        lang = lang_of(request)
        minutes = settings.PASSWORD_RESET_TIMEOUT // 60
        _send(user, lang, 'Reset your Payroll password', [
            tr('We received a request to reset the password of your Payroll account ({username}).',
               lang, username=user.username),
            '',
            tr('Open this link within {minutes} minutes to choose a new password:', lang, minutes=minutes),
            _link(user),
            '',
            tr('The link works only once. If you did not ask for this, ignore this email; '
               'your password stays the same.', lang),
        ])


class ResetConfirmView(APIView):
    """Body: {"uid": "...", "token": "...", "password": "new password"}."""
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ResetConfirmThrottle]

    def post(self, request):
        body = ResetConfirmSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        user = _user_from_uid(data['uid'])
        if user is None or not default_token_generator.check_token(user, data['token']):
            return Response({'code': 'invalid_link', 'detail': INVALID_TEXT}, status=400)
        try:
            check_password(data['password'], user)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({'password': exc.detail})
        with transaction.atomic():   # the change and its audit entry succeed or fail together
            user.set_password(data['password'])
            user.save(update_fields=['password'])
            user.end_sessions()
            _audit(request, user, Action.PASSWORD_RESET_COMPLETED, f'{user.username}: new password set from emailed link')
        try:
            lang = lang_of(request)
            when = timezone.localtime().strftime('%d %b %Y, %H:%M')
            _send(user, lang, 'Your Payroll password was changed', [
                tr('The password of your Payroll account ({username}) was changed on {when} IST.',
                   lang, username=user.username, when=when),
                '',
                tr('If this was not you, contact your company administrator immediately.', lang),
            ])
        except Exception:
            log.exception('password changed notice failed for user id %s', user.pk)
        return Response({'detail': 'Password updated. You can sign in now.'})
