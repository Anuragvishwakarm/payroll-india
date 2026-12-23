from django.db import transaction
from rest_framework import mixins
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import GenericViewSet

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import CanManage, HasCompany, NotEmployeeRole

from . import lwf, services
from .lwf_serializers import LWFRuleSerializer
from .models import LWFRule

Action = AuditLog.Action


def _detail(rule):
    months = ','.join(str(m) for m in rule.months)
    return (f'{rule.state}: employee {rule.employee_amount:.2f}, employer {rule.employer_amount:.2f}, '
            f'months {months}, from {rule.effective_from:%Y-%m-%d}')


class LWFRuleViewSet(TenantQuerysetMixin, mixins.CreateModelMixin, mixins.ListModelMixin,
                     mixins.RetrieveModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin,
                     GenericViewSet):
    """Admin and HR write, finance reads. A change sends calculated runs from its start month back to draft."""
    queryset = LWFRule.objects.all()
    serializer_class = LWFRuleSerializer
    permission_classes = [IsAuthenticated, HasCompany, NotEmployeeRole, CanManage]

    def get_queryset(self):
        qs = super().get_queryset()
        state = self.request.query_params.get('state')
        return qs.filter(state=state) if state else qs

    def perform_create(self, serializer):
        company = self.request.user.company
        with transaction.atomic():   # the rule and its audit entry succeed or fail together
            rule = serializer.save(company=company)
            services.invalidate_from(company, rule.effective_from.replace(day=1))
            audit.record(self.request, Action.LWF_RULE_ADDED, detail=_detail(rule))

    def perform_update(self, serializer):
        company = self.request.user.company
        old_from = serializer.instance.effective_from
        with transaction.atomic():
            rule = serializer.save()
            services.invalidate_from(company, min(old_from, rule.effective_from).replace(day=1))
            audit.record(self.request, Action.LWF_RULE_CHANGED, detail=_detail(rule))

    def perform_destroy(self, instance):
        company = self.request.user.company
        hit = lwf.closed_months(company.id, instance.effective_from, instance.effective_to, instance.months)
        if hit:
            raise ValidationError(f'Payroll for {hit[0]:%B %Y} is already approved. Reopen that run first.')
        with transaction.atomic():
            detail, start = _detail(instance), instance.effective_from
            instance.delete()
            services.invalidate_from(company, start.replace(day=1))
            audit.record(self.request, Action.LWF_RULE_REMOVED, detail=detail)
