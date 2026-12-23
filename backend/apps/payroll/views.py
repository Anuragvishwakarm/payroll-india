from django.db import transaction
from django.http import HttpResponse
from rest_framework import mixins, status
from rest_framework.decorators import action
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ReadOnlyModelViewSet

from apps.accounts.models import User
from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core import notify
from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import HasCompany, NotEmployeeRole

from . import exports, services
from .engine import PayrollError
from .models import PayrollRun, Payslip
from .serializers import PayrollRunSerializer, PayslipSerializer

PREPARE = (User.Role.COMPANY_ADMIN, User.Role.HR)          # create, calculate, reopen
APPROVE = (User.Role.COMPANY_ADMIN, User.Role.FINANCE)     # approve, lock, bank file
Action = AuditLog.Action


class ExportUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = 'Files cannot be made right now.'


def _deliver(request, audit_action, build, content_type, run, payslip=None):
    """build() -> (bytes, file name, record count). Every successful download is written to the audit log."""
    try:
        content, filename, count = build()
    except exports.ExportError as exc:
        raise ValidationError(exc.problems)
    except exports.FontsMissing as exc:
        raise ExportUnavailable(str(exc))
    audit.record(request, audit_action, run=run, payslip=payslip, count=count, file_name=filename,
                 content=content)
    response = HttpResponse(content, content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response['Cache-Control'] = 'no-store'
    return response


class PayrollRunViewSet(TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                        mixins.RetrieveModelMixin, GenericViewSet):
    queryset = PayrollRun.objects.all()
    serializer_class = PayrollRunSerializer
    permission_classes = [IsAuthenticated, HasCompany, NotEmployeeRole]

    def _require(self, roles):
        if self.request.user.role not in roles:
            raise PermissionDenied('Your role cannot do this.')

    def create(self, request, *args, **kwargs):
        self._require(PREPARE)
        return super().create(request, *args, **kwargs)

    def _transition(self, func, *args, audit_action=None):
        run = self.get_object()
        try:
            with transaction.atomic():  # the change and its audit entry succeed or fail together
                run = func(run, *args)
                if audit_action:
                    audit.record(self.request, audit_action, run=run)
        except PayrollError as exc:
            raise ValidationError(str(exc))
        return Response(self.get_serializer(run).data)

    @action(detail=True, methods=['post'])
    def calculate(self, request, pk=None):
        self._require(PREPARE)
        response = self._transition(services.calculate_run)
        notify.run_calculated(self.get_object(), request.user)
        return response

    @action(detail=True, methods=['post'])
    def reopen(self, request, pk=None):
        self._require(PREPARE)
        return self._transition(services.reopen_run, audit_action=Action.RUN_REOPENED)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        self._require(APPROVE)
        response = self._transition(services.approve_run, request.user, audit_action=Action.RUN_APPROVED)
        notify.payslips_ready(self.get_object())
        return response

    @action(detail=True, methods=['post'])
    def lock(self, request, pk=None):
        self._require(APPROVE)
        return self._transition(services.lock_run, request.user, audit_action=Action.RUN_LOCKED)

    @action(detail=True, methods=['get'], url_path='payslips-zip')
    def payslips_zip(self, request, pk=None):
        run = self.get_object()
        return _deliver(request, Action.PAYSLIPS_ZIP, lambda: exports.run_zip(run), 'application/zip', run)

    @action(detail=True, methods=['get'], url_path='bank-file')
    def bank_file(self, request, pk=None):
        self._require(APPROVE)
        run = self.get_object()
        return _deliver(request, Action.BANK_FILE, lambda: exports.bank_file(run), 'text/csv', run)

    @action(detail=True, methods=['get'], url_path='salary-register')
    def salary_register(self, request, pk=None):
        run = self.get_object()
        return _deliver(request, Action.SALARY_REGISTER, lambda: exports.salary_register(run),
                        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', run)


class PayslipViewSet(TenantQuerysetMixin, ReadOnlyModelViewSet):
    queryset = Payslip.objects.select_related('employee', 'run').prefetch_related('lines')
    serializer_class = PayslipSerializer
    permission_classes = [IsAuthenticated, HasCompany]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.role == User.Role.EMPLOYEE:  # own payslips, and only once approved
            qs = qs.filter(employee__user=user,
                           run__status__in=[PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED])
        for param, field in (('run', 'run_id'), ('employee', 'employee_id')):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    @action(detail=True, methods=['get'])
    def pdf(self, request, pk=None):
        payslip = self.get_object()
        return _deliver(
            request, Action.PAYSLIP_PDF,
            lambda: (exports.payslip_pdf(payslip), exports.payslip_filename(payslip), 1),
            'application/pdf', payslip.run, payslip)
