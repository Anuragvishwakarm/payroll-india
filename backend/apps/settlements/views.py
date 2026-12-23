from django.db import transaction
from django.http import HttpResponse
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.accounts.models import User
from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core import notify
from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import HasCompany, NotEmployeeRole

from . import exports, services
from .models import Settlement, SettlementItem
from .serializers import ItemSerializer, SettlementSerializer

PREPARE = (User.Role.COMPANY_ADMIN, User.Role.HR)        # create, edit, calculate, reopen, waive
APPROVE = (User.Role.COMPANY_ADMIN, User.Role.FINANCE)   # approve, lock, bank file
Action = AuditLog.Action
BASE_PERMISSIONS = [IsAuthenticated, HasCompany, NotEmployeeRole]


class ExportUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = 'Files cannot be made right now.'


def _deliver(request, audit_action, build, content_type, settlement):
    """build() -> (bytes, file name, count). The audit entry is written before anything is served."""
    try:
        content, filename, count = build()
    except exports.ExportError as exc:
        raise ValidationError(exc.problems)
    except exports.FontsMissing as exc:
        raise ExportUnavailable(str(exc))
    audit.record(request, audit_action, settlement=settlement, count=count, file_name=filename, content=content)
    response = HttpResponse(content, content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response['Cache-Control'] = 'no-store'
    return response


class RoleGate:
    def _require(self, roles):
        if self.request.user.role not in roles:
            raise PermissionDenied('Your role cannot do this.')


class SettlementViewSet(RoleGate, TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                        mixins.RetrieveModelMixin, mixins.UpdateModelMixin, GenericViewSet):
    queryset = Settlement.objects.select_related('employee', 'company').prefetch_related('items', 'lines')
    serializer_class = SettlementSerializer
    permission_classes = BASE_PERMISSIONS

    def create(self, request, *args, **kwargs):
        self._require(PREPARE)
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        self._require(PREPARE)
        if self.get_object().status not in services.EDITABLE:
            raise ValidationError('This settlement is already approved. Reopen it before editing.')
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        instance = serializer.save()
        if services.invalidate(instance):
            instance.status = Settlement.Status.DRAFT

    def _transition(self, func, *args, audit_action=None):
        settlement = self.get_object()
        try:
            with transaction.atomic():   # the change and its audit entry succeed or fail together
                settlement = func(settlement, *args)
                if audit_action:
                    audit.record(self.request, audit_action, settlement=settlement)
        except services.SettlementError as exc:
            raise ValidationError(str(exc))
        return Response(self.get_serializer(self.get_queryset().get(pk=settlement.pk)).data)

    @action(detail=True, methods=['post'])
    def calculate(self, request, pk=None):
        self._require(PREPARE)
        response = self._transition(services.calculate_settlement)
        notify.settlement_calculated(self.get_object(), request.user)
        return response

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        self._require(APPROVE)
        return self._transition(services.approve_settlement, request.user,
                                audit_action=Action.SETTLEMENT_APPROVED)

    @action(detail=True, methods=['post'])
    def reopen(self, request, pk=None):
        self._require(PREPARE)
        return self._transition(services.reopen_settlement, audit_action=Action.SETTLEMENT_REOPENED)

    @action(detail=True, methods=['post'])
    def lock(self, request, pk=None):
        self._require(APPROVE)
        return self._transition(services.lock_settlement, request.user, audit_action=Action.SETTLEMENT_LOCKED)

    @action(detail=True, methods=['post'], url_path='waive-notice')
    def waive_notice(self, request, pk=None):
        """Body: {"waived": true, "note": "why"}. Recorded in the audit log."""
        self._require(PREPARE)
        waived, note = bool(request.data.get('waived', True)), str(request.data.get('note', ''))
        return self._transition(lambda s: services.set_notice_waiver(s, waived, note),
                                audit_action=Action.NOTICE_WAIVER)

    @action(detail=True, methods=['get'], url_path='statement-pdf')
    def statement_pdf(self, request, pk=None):
        s = self.get_object()
        return _deliver(request, Action.SETTLEMENT_PDF, lambda: exports.statement_pdf(s), 'application/pdf', s)

    @action(detail=True, methods=['get'], url_path='bank-file')
    def bank_file(self, request, pk=None):
        self._require(APPROVE)
        s = self.get_object()
        return _deliver(request, Action.SETTLEMENT_BANK, lambda: exports.bank_file(s), 'text/csv', s)


    @action(detail=False, methods=['get'], url_path='bank-file')
    def bank_file_batch(self, request):
        """One bank file for every approved or locked settlement whose final month is ?month=YYYY-MM."""
        self._require(APPROVE)
        import re
        from datetime import date

        from django.http import HttpResponse
        raw = request.query_params.get('month', '')
        if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', raw):
            raise ValidationError('month is required as YYYY-MM.')
        month = date(int(raw[:4]), int(raw[5:]), 1)
        try:
            content, filename, count = exports.bank_file_batch(self.get_queryset(), month)
        except exports.ExportError as exc:
            raise ValidationError(exc.problems)
        audit.record(request, Action.SETTLEMENT_BANK, run=None, count=count, file_name=filename, content=content)
        response = HttpResponse(content, content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Cache-Control'] = 'no-store'
        return response


class SettlementItemViewSet(RoleGate, TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                            mixins.RetrieveModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin,
                            GenericViewSet):
    queryset = SettlementItem.objects.select_related('settlement')
    serializer_class = ItemSerializer
    permission_classes = BASE_PERMISSIONS

    def get_queryset(self):
        qs = super().get_queryset()
        settlement = self.request.query_params.get('settlement')
        return qs.filter(settlement_id=settlement) if settlement else qs

    def _check_editable(self, settlement):
        if settlement.status not in services.EDITABLE:
            raise ValidationError('This settlement is already approved. Reopen it before editing.')

    def create(self, request, *args, **kwargs):
        self._require(PREPARE)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        item = serializer.save(company=self.request.user.company)
        services.invalidate(item.settlement)

    def update(self, request, *args, **kwargs):
        self._require(PREPARE)
        self._check_editable(self.get_object().settlement)
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        item = serializer.save()
        services.invalidate(item.settlement)

    def destroy(self, request, *args, **kwargs):
        self._require(PREPARE)
        item = self.get_object()
        self._check_editable(item.settlement)
        settlement = item.settlement
        item.delete()
        services.invalidate(settlement)
        return Response(status=status.HTTP_204_NO_CONTENT)
