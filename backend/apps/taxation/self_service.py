"""Employee self-service: an employee's own tax declarations, tax regime and tax summary."""
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework import mixins, serializers
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import GenericViewSet

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.compliance import services as compliance
from apps.compliance.models import Regime, TaxDeductionRule
from apps.core.permissions import HasCompany

from . import services
from .models import InvestmentDeclaration, RegimeChoice, TaxOpeningBalance, TdsComputation

ZERO = Decimal('0')
Status = InvestmentDeclaration.Status


def current_tax_year():
    return services.tax_year_of(timezone.localdate())


def _text(value):
    return None if value is None else str(value)


class HasEmployeeRecord(BasePermission):
    """The signed-in user must be linked to an employee record of their own company."""
    message = 'Your user is not linked to an employee record.'

    def has_permission(self, request, view):
        employee = getattr(request.user, 'employee_profile', None)
        return employee is not None and employee.company_id == request.user.company_id


PERMISSIONS = [IsAuthenticated, HasCompany, HasEmployeeRecord]


def my_employee(request):
    return request.user.employee_profile


def _requested_tax_year(request):
    value = request.query_params.get('tax_year')
    if not value:
        return current_tax_year()
    try:
        return int(value)
    except ValueError:
        raise ValidationError({'tax_year': 'Enter a year such as 2026.'})


def regime_state(employee, tax_year):
    choice = RegimeChoice.objects.filter(employee=employee, tax_year=tax_year).first()
    return {'tax_year': tax_year, 'regime': choice.regime if choice else employee.tax_regime,
            'is_default': choice is None, 'can_change': not services.regime_locked(employee, tax_year)}


class MyDeclarationSerializer(serializers.ModelSerializer):
    class Meta:
        model = InvestmentDeclaration
        fields = ['id', 'tax_year', 'category', 'declared_amount', 'remarks', 'status', 'verified_amount',
                  'verifier_note', 'verified_at']
        read_only_fields = ['status', 'verified_amount', 'verifier_note', 'verified_at']

    def validate_tax_year(self, value):
        if value != current_tax_year():
            raise serializers.ValidationError(
                f'Declarations can only be made for the current tax year ({current_tax_year()}).')
        return value

    def validate_category(self, value):
        if not TaxDeductionRule.objects.filter(code=value).exists():
            raise serializers.ValidationError('Unknown deduction category.')
        return value

    def validate(self, attrs):
        employee = self.context['request'].user.employee_profile
        if self.instance is None:
            if InvestmentDeclaration.objects.filter(employee=employee, tax_year=attrs['tax_year'],
                                                    category=attrs['category']).exists():
                raise serializers.ValidationError('You already have a declaration for this category. Edit it instead.')
            return attrs
        line = self.instance
        if line.tax_year != current_tax_year():
            raise serializers.ValidationError('This tax year is closed for changes.')
        if line.status == Status.VERIFIED:
            raise serializers.ValidationError('HR has verified this declaration. Ask HR to reopen it before changing it.')
        for field in ('tax_year', 'category'):
            if field in attrs and attrs[field] != getattr(line, field):
                raise serializers.ValidationError({field: 'Cannot be changed. Create a new declaration instead.'})
        return attrs


class MyDeclarationViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                           mixins.UpdateModelMixin, GenericViewSet):
    """No delete: set the amount to zero instead, so payroll approval can notice the change."""
    serializer_class = MyDeclarationSerializer
    permission_classes = PERMISSIONS

    def get_queryset(self):
        user = self.request.user
        qs = InvestmentDeclaration.objects.filter(company=user.company, employee=user.employee_profile)
        tax_year = self.request.query_params.get('tax_year')
        if tax_year:
            qs = qs.filter(tax_year=tax_year)
        return qs.order_by('tax_year', 'category')

    def perform_create(self, serializer):
        user = self.request.user
        serializer.save(company=user.company, employee=user.employee_profile)

    def perform_update(self, serializer):
        """Any change by the employee puts the line back in front of HR."""
        serializer.save(status=Status.PENDING, verified_amount=None, verified_by=None, verified_at=None)


class RegimeInputSerializer(serializers.Serializer):
    tax_year = serializers.IntegerField()
    regime = serializers.ChoiceField(choices=Regime.choices)


class MyRegimeView(APIView):
    permission_classes = PERMISSIONS

    def get(self, request):
        return Response(regime_state(my_employee(request), _requested_tax_year(request)))

    def post(self, request):
        """Body: {"tax_year": 2026, "regime": "old" or "new"}. Allowed until the first approved payslip."""
        body = RegimeInputSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        employee, tax_year, regime = my_employee(request), body.validated_data['tax_year'], body.validated_data['regime']
        if tax_year != current_tax_year():
            raise ValidationError({'tax_year': f'You can only choose a regime for the current tax year ({current_tax_year()}).'})
        try:
            with transaction.atomic():
                services.set_regime(request.user.company, employee, tax_year, regime)
                audit.record(request, AuditLog.Action.REGIME_CHANGED, employee=employee,
                             detail=f'{tax_year}: {regime}')
        except services.TaxationError as exc:
            raise ValidationError(str(exc))
        return Response(regime_state(employee, tax_year))


class DeductionCategoriesView(APIView):
    """The deduction codes an employee can declare, with their yearly limits."""
    permission_classes = PERMISSIONS

    def get(self, request):
        try:
            rules = compliance.get_deduction_rules(timezone.localdate())
        except compliance.RuleNotFound:
            return Response([])
        return Response([
            {'code': code, 'name': rule.name, 'annual_limit': _text(rule.annual_limit), 'allowed_old': rule.allowed_old,
             'allowed_new': rule.allowed_new}
            for code, rule in sorted(rules.items(), key=lambda item: item[0])])


class MyTaxSummaryView(APIView):
    """Declarations, regime and the tax deducted so far, from approved payslips only."""
    permission_classes = PERMISSIONS

    def get(self, request):
        employee, tax_year = my_employee(request), _requested_tax_year(request)
        month = timezone.localdate().replace(day=1)
        lines = list(InvestmentDeclaration.objects.filter(employee=employee, tax_year=tax_year)
                     .order_by('category'))
        computations = list(TdsComputation.objects.filter(
            employee=employee, tax_year=tax_year, payslip__run__status__in=services.APPROVED).order_by('month'))
        opening = TaxOpeningBalance.objects.filter(employee=employee, tax_year=tax_year).first()
        latest = computations[-1] if computations else None
        return Response({
            'tax_year': tax_year,
            'regime': regime_state(employee, tax_year),
            'proof_cutoff_reached': services.proof_cutoff_reached(month),
            'declared_total': _text(sum((d.declared_amount for d in lines), ZERO)),
            'verified_total': _text(sum((d.verified_amount or ZERO for d in lines), ZERO)),
            'declarations': [
                {'category': d.category, 'status': d.status, 'declared_amount': _text(d.declared_amount),
                 'verified_amount': _text(d.verified_amount),
                 'counted_now': _text(services.effective_amount(d, month))} for d in lines],
            'opening': None if opening is None else {
                'taxable_income': _text(opening.taxable_income), 'tds_deducted': _text(opening.tds_deducted),
                'covers_through': _text(opening.covers_through)},
            'months': [
                {'month': _text(c.month), 'regime': c.regime,
                 'taxable_income_month': _text(c.taxable_income_month), 'tds_amount': _text(c.tds_amount)}
                for c in computations],
            'tds_deducted_so_far': _text(sum((c.tds_amount for c in computations), ZERO)),
            'projected': None if latest is None else {
                'as_of_month': _text(latest.month), 'taxable_income_annual': _text(latest.taxable_income_annual),
                'annual_tax': _text(latest.annual_tax)}})