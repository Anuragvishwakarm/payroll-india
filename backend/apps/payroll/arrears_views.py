from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Count, Q, Sum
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
from apps.core.permissions import HasCompany, NotEmployeeRole

from . import arrears, statements
from .arrears_serializers import ArrearsStatementDetailSerializer, ArrearsStatementSerializer
from .models import ArrearsStatement

PREPARE = (User.Role.COMPANY_ADMIN, User.Role.HR)        # create, calculate, edit lines, delete
APPROVE = (User.Role.COMPANY_ADMIN, User.Role.FINANCE)   # post
Action = AuditLog.Action


def _detail(st, extra=''):
    text = f'Revision from {st.revision.effective_from:%Y-%m-%d}, paid in {st.pay_month:%Y-%m}'
    return f'{text}. {extra}' if extra else text


class ArrearsViewSet(TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                     mixins.RetrieveModelMixin, mixins.DestroyModelMixin, GenericViewSet):
    """Admin and HR prepare, admin and finance post. Finance reads."""
    queryset = ArrearsStatement.objects.select_related('employee', 'revision')
    permission_classes = [IsAuthenticated, HasCompany, NotEmployeeRole]

    def _require(self, roles):
        if self.request.user.role not in roles:
            raise PermissionDenied('Your role cannot do this.')

    def get_serializer_class(self):
        if self.action in ('retrieve', 'calculate', 'post_statement', 'line'):
            return ArrearsStatementDetailSerializer
        return ArrearsStatementSerializer

    def get_queryset(self):
        qs = super().get_queryset().annotate(
            line_count=Count('lines'),
            payable_count=Count('lines', filter=Q(lines__included=True, lines__amount__gt=0)),
            total_amount=Sum('lines__amount', filter=Q(lines__included=True)))
        employee = self.request.query_params.get('employee')
        if employee:
            qs = qs.filter(employee_id=employee)
        if self.action != 'list':
            qs = qs.prefetch_related('lines')
        return qs

    def _respond(self, st):
        return Response(self.get_serializer(self.get_queryset().get(pk=st.pk)).data)

    def create(self, request, *args, **kwargs):
        self._require(PREPARE)
        return super().create(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        self._require(PREPARE)
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, instance):
        detail, employee = _detail(instance), instance.employee
        try:
            with transaction.atomic():
                arrears.delete_statement(instance)
                audit.record(self.request, Action.ARREARS_DELETED, employee=employee, detail=detail)
        except arrears.ArrearsError as exc:
            raise ValidationError(str(exc))

    @action(detail=True, methods=['post'])
    def calculate(self, request, pk=None):
        self._require(PREPARE)
        st = self.get_object()
        try:
            with transaction.atomic():
                st, count, total = arrears.calculate(st)
                transaction.on_commit(lambda: notify.arrears_calculated(st, self.request.user))
                audit.record(self.request, Action.ARREARS_CALCULATED, employee=st.employee, count=count,
                             detail=_detail(st, f'{count} month(s), total {total:.2f}'))
        except arrears.ArrearsError as exc:
            raise ValidationError(str(exc))
        return self._respond(st)

    @action(detail=True, methods=['post'], url_path='post')
    def post_statement(self, request, pk=None):
        self._require(APPROVE)
        st = self.get_object()
        try:
            with transaction.atomic():
                st, count, total = arrears.post(st, request.user)
                audit.record(self.request, Action.ARREARS_POSTED, employee=st.employee, count=count,
                             detail=_detail(st, f'Arrears adjustment {total:.2f}'))
        except arrears.ArrearsError as exc:
            raise ValidationError(str(exc))
        return self._respond(st)

    @action(detail=True, methods=['patch'], url_path=r'lines/(?P<line_id>\d+)')
    def line(self, request, pk=None, line_id=None):
        """Body: {"amount": "5000.00", "included": true}. Either field may be left out."""
        self._require(PREPARE)
        st = self.get_object()
        amount, raw = None, request.data.get('amount')
        if raw not in (None, ''):
            try:
                amount = Decimal(str(raw))
            except InvalidOperation:
                raise ValidationError({'amount': 'Enter a valid amount.'})
            if not amount.is_finite():
                raise ValidationError({'amount': 'Enter a valid amount.'})
        included = request.data.get('included')
        if included is not None:
            included = str(included).lower() in ('true', '1')
        try:
            with transaction.atomic():
                line = arrears.change_line(st, int(line_id), amount, included)
                audit.record(self.request, Action.ARREARS_LINE_CHANGED, employee=st.employee,
                             detail=_detail(st, f"{line.month:%Y-%m} {line.amount:.2f}, "
                                                f"{'included' if line.included else 'excluded'}"))
        except arrears.ArrearsError as exc:
            raise ValidationError(str(exc))
        return self._respond(st)


    @action(detail=True, methods=['get'])
    def statement(self, request, pk=None):
        """?file=pdf (default) or ?file=xlsx. Admin, HR and finance only; every download is audited."""
        self._require(PREPARE + APPROVE)
        st = self.get_object()
        kind = request.query_params.get('file', 'pdf')
        try:
            content, name, count = statements.arrears_file(st, kind)
        except (statements.ExportError, statements.FontsMissing) as exc:
            raise ValidationError(str(exc))
        audit.record(request, Action.ARREARS_STATEMENT, employee=st.employee, count=count, file_name=name,
                     content=content, detail=_detail(st, f'Statement {kind}'))
        return statements.file_response(content, name)
