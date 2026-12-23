from django.db import transaction
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.accounts.models import User
from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core import notify
from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import HasCompany

from . import loans, statements
from .loan_serializers import LoanSerializer
from .models import Loan

PREPARE = (User.Role.COMPANY_ADMIN, User.Role.HR)        # create, edit a draft, skip an EMI, cancel a draft
APPROVE = (User.Role.COMPANY_ADMIN, User.Role.FINANCE)   # approve, cancel, close
Action = AuditLog.Action


def _detail(loan, extra=''):
    text = (f'{loan.employee.employee_code} {loan.kind} {loan.principal:.2f} in {loan.installments} EMIs '
            f'from {loan.start_month:%Y-%m}')
    return f'{text}. {extra}' if extra else text


class LoanViewSet(TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                  mixins.RetrieveModelMixin, mixins.UpdateModelMixin, GenericViewSet):
    """Staff and finance read everything; an employee reads only their own approved or closed loans."""
    queryset = Loan.objects.select_related('employee').prefetch_related('schedule')
    serializer_class = LoanSerializer
    permission_classes = [IsAuthenticated, HasCompany]

    def _require(self, roles):
        if self.request.user.role not in roles:
            raise PermissionDenied('Your role cannot do this.')

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.role == User.Role.EMPLOYEE:
            return qs.filter(employee__user=user, status__in=[Loan.Status.APPROVED, Loan.Status.CLOSED])
        for param, field in (('employee', 'employee_id'), ('status', 'status')):
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    def create(self, request, *args, **kwargs):
        self._require(PREPARE)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        with transaction.atomic():   # the loan, its schedule and its audit entry succeed or fail together
            loan = serializer.save(company=self.request.user.company)
            transaction.on_commit(lambda: notify.loan_requested(loan, self.request.user))
            loans.build_schedule(loan)
            audit.record(self.request, Action.LOAN_CREATED, employee=loan.employee, detail=_detail(loan))

    def update(self, request, *args, **kwargs):
        self._require(PREPARE)
        if self.get_object().status != Loan.Status.DRAFT:
            raise ValidationError('Only a draft loan can be edited.')
        return super().update(request, *args, **kwargs)

    def perform_update(self, serializer):
        with transaction.atomic():
            loan = serializer.save()
            loan.schedule.all().delete()
            loans.build_schedule(loan)
            audit.record(self.request, Action.LOAN_CHANGED, employee=loan.employee, detail=_detail(loan))

    def _respond(self, loan):
        return Response(self.get_serializer(self.get_queryset().get(pk=loan.pk)).data)

    def _transition(self, func, audit_action, extra=''):
        loan = self.get_object()
        try:
            with transaction.atomic():
                loan = func(loan)
                audit.record(self.request, audit_action, employee=loan.employee, detail=_detail(loan, extra))
        except loans.LoanError as exc:
            raise ValidationError(str(exc))
        return self._respond(loan)

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        self._require(APPROVE)
        return self._transition(lambda loan: loans.approve_loan(loan, request.user), Action.LOAN_APPROVED)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        self._require(PREPARE + APPROVE if self.get_object().status == Loan.Status.DRAFT else APPROVE)
        return self._transition(loans.cancel_loan, Action.LOAN_CANCELLED)

    @action(detail=True, methods=['post'])
    def close(self, request, pk=None):
        """Body: {"note": "how the balance was paid"}. The balance was settled outside payroll."""
        self._require(APPROVE)
        note = str(request.data.get('note', ''))
        return self._transition(lambda loan: loans.close_loan(loan, note), Action.LOAN_CLOSED, note[:120])

    @action(detail=True, methods=['post'])
    def skip(self, request, pk=None):
        """Body: {"installment": id, "reason": "why"}. Pushes the EMI to the end of the schedule."""
        self._require(PREPARE)
        loan = self.get_object()
        reason = str(request.data.get('reason', ''))
        try:
            installment_id = int(request.data.get('installment'))
        except (TypeError, ValueError):
            raise ValidationError('Choose the EMI to skip.')
        try:
            with transaction.atomic():
                loan, inst = loans.skip_installment(loan, installment_id, reason)
                audit.record(self.request, Action.LOAN_EMI_SKIPPED, employee=loan.employee,
                             detail=_detail(loan, f'{inst.month:%b %Y} EMI skipped: {reason.strip()[:100]}'))
        except loans.LoanError as exc:
            raise ValidationError(str(exc))
        return self._respond(loan)


    @action(detail=True, methods=['get'])
    def statement(self, request, pk=None):
        """?file=pdf (default) or ?file=xlsx. Admin, HR and finance only; every download is audited."""
        self._require(PREPARE + APPROVE)
        loan = self.get_object()
        kind = request.query_params.get('file', 'pdf')
        try:
            content, name, count = statements.loan_file(loan, kind)
        except (statements.ExportError, statements.FontsMissing) as exc:
            raise ValidationError(str(exc))
        audit.record(request, Action.LOAN_STATEMENT, employee=loan.employee, count=count, file_name=name,
                     content=content, detail=_detail(loan, f'Statement {kind}'))
        return statements.file_response(content, name)
