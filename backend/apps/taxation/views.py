from django.db import transaction
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.accounts.models import User
from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import HasCompany

from . import services
from .models import (InvestmentDeclaration, RegimeChoice, TaxableAdjustment, TaxOpeningBalance,
                     TdsComputation)
from .serializers import (AdjustmentSerializer, ComputationSerializer, DeclarationSerializer,
                          OpeningBalanceSerializer, RegimeChoiceSerializer, RejectSerializer,
                          VerifySerializer)

READ = (User.Role.COMPANY_ADMIN, User.Role.HR, User.Role.FINANCE)
WRITE = (User.Role.COMPANY_ADMIN, User.Role.HR)
Action = AuditLog.Action


class TaxPermission(BasePermission):
    def has_permission(self, request, view):
        roles = READ if request.method in SAFE_METHODS else WRITE
        return request.user.role in roles


class TaxBase(TenantQuerysetMixin, GenericViewSet):
    permission_classes = [IsAuthenticated, HasCompany, TaxPermission]
    filters = {'employee': 'employee_id', 'tax_year': 'tax_year'}  # query parameter -> field

    def get_queryset(self):
        qs = super().get_queryset()
        for param, field in self.filters.items():
            value = self.request.query_params.get(param)
            if value:
                qs = qs.filter(**{field: value})
        return qs


class TaxViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                 mixins.UpdateModelMixin, TaxBase):
    """No delete on purpose: set an amount to zero instead, so approval can notice the change."""

    def perform_create(self, serializer):
        # explicit, so the company is stamped whatever the mixin order is
        serializer.save(company=self.request.user.company)


class DeclarationViewSet(TaxViewSet):
    queryset = InvestmentDeclaration.objects.all()
    serializer_class = DeclarationSerializer

    def _apply(self, func, audit_action, **kwargs):
        declaration = self.get_object()
        try:
            with transaction.atomic():   # the decision and its audit entry succeed or fail together
                declaration = func(declaration, **kwargs)
                detail = f'{declaration.category} {declaration.tax_year}: {declaration.status}'
                if declaration.verified_amount is not None:
                    detail += f' {declaration.verified_amount:.2f}'
                audit.record(self.request, audit_action, employee=declaration.employee, detail=detail)
        except services.TaxationError as exc:
            raise ValidationError(str(exc))
        return Response(self.get_serializer(declaration).data)

    @action(detail=True, methods=['post'])
    def verify(self, request, pk=None):
        """Body: {"verified_amount": optional, defaults to the declared amount, "note": optional}."""
        body = VerifySerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return self._apply(services.verify_declaration, Action.DECLARATION_VERIFIED, user=request.user,
                           amount=body.validated_data.get('verified_amount'),
                           note=body.validated_data.get('note', ''))

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        """Body: {"note": "reason"}."""
        body = RejectSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return self._apply(services.reject_declaration, Action.DECLARATION_REJECTED, user=request.user,
                           note=body.validated_data['note'])

    @action(detail=True, methods=['post'])
    def unverify(self, request, pk=None):
        return self._apply(services.unverify_declaration, Action.DECLARATION_UNVERIFIED)


class OpeningBalanceViewSet(TaxViewSet):
    queryset = TaxOpeningBalance.objects.all()
    serializer_class = OpeningBalanceSerializer


class AdjustmentViewSet(TaxViewSet):
    queryset = TaxableAdjustment.objects.all()
    serializer_class = AdjustmentSerializer
    filters = {'employee': 'employee_id', 'month': 'month'}


class RegimeChoiceViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, TaxBase):
    queryset = RegimeChoice.objects.all()
    serializer_class = RegimeChoiceSerializer

    def perform_create(self, serializer):
        data = serializer.validated_data
        try:
            with transaction.atomic():
                serializer.instance = services.set_regime(
                    self.request.user.company, data['employee'], data['tax_year'], data['regime'])
                audit.record(self.request, Action.REGIME_CHANGED, employee=data['employee'],
                             detail=f"{data['tax_year']}: {data['regime']}")
        except services.TaxationError as exc:
            raise ValidationError(str(exc))


class ComputationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, TaxBase):
    queryset = TdsComputation.objects.all()
    serializer_class = ComputationSerializer
    filters = {'employee': 'employee_id', 'tax_year': 'tax_year', 'run': 'payslip__run_id'}

from rest_framework.views import APIView  # noqa: E402


class DeductionCategoryView(APIView):
    """Deduction categories with names and limits, for staff checking or entering declarations."""
    permission_classes = [IsAuthenticated, HasCompany, TaxPermission]

    def get(self, request):
        from django.utils import timezone

        from apps.compliance import services as compliance
        try:
            rules = compliance.get_deduction_rules(timezone.localdate())
        except compliance.RuleNotFound:
            return Response([])
        return Response([
            {'code': code, 'name': rule.name,
             'annual_limit': None if rule.annual_limit is None else str(rule.annual_limit),
             'allowed_old': rule.allowed_old, 'allowed_new': rule.allowed_new}
            for code, rule in sorted(rules.items())])