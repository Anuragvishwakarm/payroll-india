from django.db import transaction
from django.utils.dateparse import parse_date
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import CanManage, HasCompany, NotEmployeeRole

from . import adjustment_bulk, services
from .adjustment_serializers import CLOSED, AdjustmentSerializer, BulkAdjustmentSerializer
from .models import PayrollAdjustment, PayrollRun

Action = AuditLog.Action


def _detail(adj):
    return f'{adj.employee.employee_code} {adj.kind} {adj.amount:.2f} for {adj.month:%Y-%m}'


class AdjustmentViewSet(TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                        mixins.RetrieveModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin,
                        GenericViewSet):
    """Admin and HR write, finance reads. Locked once the month's run is approved."""
    queryset = PayrollAdjustment.objects.select_related('employee')
    serializer_class = AdjustmentSerializer
    permission_classes = [IsAuthenticated, HasCompany, NotEmployeeRole, CanManage]

    def get_queryset(self):
        qs = super().get_queryset()
        month = self.request.query_params.get('month')
        if month:
            parsed = parse_date(month)
            if not parsed:
                raise ValidationError({'month': 'Use YYYY-MM-DD.'})
            qs = qs.filter(month=parsed)
        employee = self.request.query_params.get('employee')
        return qs.filter(employee_id=employee) if employee else qs

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        """Upload many adjustments for one month:
        {"month": "2026-12-01", "rows": [{"employee_code": "E1", "type": "bonus", "amount": "5000"}]}.
        All rows are checked first; if any is wrong nothing is saved."""
        data = BulkAdjustmentSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        company, month = request.user.company, data.validated_data['month']
        try:
            with transaction.atomic():
                result = adjustment_bulk.upload(company, month, data.validated_data['rows'],
                                                data.validated_data['allow_duplicates'])
                services.invalidate_run(company, month)
                audit.record(request, Action.ADJUSTMENT_BULK, count=result['saved'],
                             detail=f"{result['saved']} adjustments for {month:%Y-%m}: "
                                    f"earnings {result['earnings']}, deductions {result['deductions']}")
        except adjustment_bulk.BulkValidationError as exc:
            return Response({'errors': exc.errors}, status=400)
        except adjustment_bulk.BulkError as exc:
            raise ValidationError(str(exc))
        return Response(result)

    def perform_create(self, serializer):
        with transaction.atomic():   # the change and its audit entry succeed or fail together
            adj = serializer.save(company=self.request.user.company)
            services.invalidate_run(self.request.user.company, adj.month)
            audit.record(self.request, Action.ADJUSTMENT_ADDED, employee=adj.employee, detail=_detail(adj))

    def perform_update(self, serializer):
        with transaction.atomic():
            adj = serializer.save()
            services.invalidate_run(self.request.user.company, adj.month)
            audit.record(self.request, Action.ADJUSTMENT_CHANGED, employee=adj.employee, detail=_detail(adj))

    def perform_destroy(self, instance):
        company = self.request.user.company
        if PayrollRun.objects.filter(company=company, month=instance.month, status__in=CLOSED).exists():
            raise ValidationError('Payroll for this month is already approved. Reopen the run first.')
        with transaction.atomic():
            detail, employee, month = _detail(instance), instance.employee, instance.month
            instance.delete()
            services.invalidate_run(company, month)
            audit.record(self.request, Action.ADJUSTMENT_REMOVED, employee=employee, detail=detail)