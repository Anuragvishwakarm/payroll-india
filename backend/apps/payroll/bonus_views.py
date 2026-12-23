from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Count, Prefetch, Q, Sum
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

from . import bonus, statements
from .bonus_serializers import BonusRunDetailSerializer, BonusRunSerializer
from .models import BonusLine, BonusRun

PREPARE = (User.Role.COMPANY_ADMIN, User.Role.HR)        # create, calculate, edit lines, delete
APPROVE = (User.Role.COMPANY_ADMIN, User.Role.FINANCE)   # post
Action = AuditLog.Action


def _detail(run, extra=''):
    text = f'FY {bonus.fy_label(run.fy_start)}, paid in {run.pay_month:%Y-%m}'
    return f'{text}. {extra}' if extra else text


class BonusRunViewSet(TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                      mixins.RetrieveModelMixin, mixins.DestroyModelMixin, GenericViewSet):
    """Admin and HR prepare, admin and finance post. Finance reads."""
    queryset = BonusRun.objects.all()
    permission_classes = [IsAuthenticated, HasCompany, NotEmployeeRole]

    def _require(self, roles):
        if self.request.user.role not in roles:
            raise PermissionDenied('Your role cannot do this.')

    def get_serializer_class(self):
        return BonusRunDetailSerializer if self.action in ('retrieve', 'calculate', 'post_run', 'line') else BonusRunSerializer

    def get_queryset(self):
        qs = super().get_queryset().annotate(
            line_count=Count('lines'),
            payable_count=Count('lines', filter=Q(lines__included=True, lines__amount__gt=0)),
            total_amount=Sum('lines__amount', filter=Q(lines__included=True)))
        if self.action != 'list':
            qs = qs.prefetch_related(Prefetch('lines', queryset=BonusLine.objects.select_related('employee')))
        return qs

    def _respond(self, run):
        return Response(self.get_serializer(self.get_queryset().get(pk=run.pk)).data)

    def create(self, request, *args, **kwargs):
        self._require(PREPARE)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.save(company=self.request.user.company)

    def destroy(self, request, *args, **kwargs):
        self._require(PREPARE)
        return super().destroy(request, *args, **kwargs)

    def perform_destroy(self, instance):
        detail = _detail(instance)
        try:
            with transaction.atomic():
                bonus.delete_run(instance)
                audit.record(self.request, Action.BONUS_DELETED, detail=detail)
        except bonus.BonusError as exc:
            raise ValidationError(str(exc))

    @action(detail=True, methods=['post'])
    def calculate(self, request, pk=None):
        self._require(PREPARE)
        run = self.get_object()
        try:
            with transaction.atomic():
                run, count, total = bonus.calculate(run)
                transaction.on_commit(lambda: notify.bonus_calculated(run, self.request.user))
                audit.record(self.request, Action.BONUS_CALCULATED, count=count,
                             detail=_detail(run, f'{count} payable, total {total:.2f}'))
        except bonus.BonusError as exc:
            raise ValidationError(str(exc))
        return self._respond(run)

    @action(detail=True, methods=['post'], url_path='post')
    def post_run(self, request, pk=None):
        self._require(APPROVE)
        run = self.get_object()
        try:
            with transaction.atomic():
                run, count, total = bonus.post(run, request.user)
                audit.record(self.request, Action.BONUS_POSTED, count=count,
                             detail=_detail(run, f'{count} Bonus adjustments, total {total:.2f}'))
        except bonus.BonusError as exc:
            raise ValidationError(str(exc))
        return self._respond(run)

    @action(detail=True, methods=['patch'], url_path=r'lines/(?P<line_id>\d+)')
    def line(self, request, pk=None, line_id=None):
        """Body: {"amount": "5000.00", "included": true}. Either field may be left out."""
        self._require(PREPARE)
        run = self.get_object()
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
                line = bonus.change_line(run, int(line_id), amount, included)
                audit.record(self.request, Action.BONUS_LINE_CHANGED, employee=line.employee,
                             detail=_detail(run, f"{line.amount:.2f}, {'included' if line.included else 'excluded'}"))
        except bonus.BonusError as exc:
            raise ValidationError(str(exc))
        return self._respond(run)


    @action(detail=True, methods=['get'])
    def statement(self, request, pk=None):
        """?file=pdf (default) or ?file=xlsx. Admin, HR and finance only; every download is audited."""
        self._require(PREPARE + APPROVE)
        run = self.get_object()
        kind = request.query_params.get('file', 'pdf')
        try:
            content, name, count = statements.bonus_file(run, kind)
        except (statements.ExportError, statements.FontsMissing) as exc:
            raise ValidationError(str(exc))
        audit.record(request, Action.BONUS_STATEMENT, count=count, file_name=name, content=content,
                     detail=_detail(run, f'Statement {kind}'))
        return statements.file_response(content, name)
