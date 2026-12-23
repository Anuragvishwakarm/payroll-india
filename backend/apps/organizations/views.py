from datetime import date

from django.db import transaction
from rest_framework.generics import RetrieveUpdateAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.viewsets import ModelViewSet

from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import CanManage, HasCompany

from .models import Branch
from .serializers import BranchSerializer, CompanySerializer


def _loan_policy(company):
    return (company.loan_max_amount, company.advance_max_amount, company.loan_max_emi_percent,
            company.loan_one_at_a_time)


def _loan_policy_text(company):
    def show(value):
        return 'no limit' if value is None else f'{value:.2f}'
    one = 'yes' if company.loan_one_at_a_time else 'no'
    return (f'Loan policy: loan max {show(company.loan_max_amount)}, advance max {show(company.advance_max_amount)}, '
            f'EMI cap {show(company.loan_max_emi_percent)} percent, one open loan {one}')


def _notify_flags(company):
    return (company.notify_payslip, company.notify_leave, company.notify_approval)


def _notify_text(company):
    def word(value):
        return 'on' if value else 'off'
    return (f'Email notices: payslip ready {word(company.notify_payslip)}, leave decided {word(company.notify_leave)}, '
            f'approval needed {word(company.notify_approval)}')


class CompanyView(RetrieveUpdateAPIView):
    """The logged-in user's own company."""
    serializer_class = CompanySerializer
    permission_classes = [IsAuthenticated, HasCompany, CanManage]

    def get_object(self):
        return self.request.user.company

    def perform_update(self, serializer):
        from apps.audit import services as audit
        from apps.audit.models import AuditLog
        from apps.payroll import services as payroll_services
        before = serializer.instance.overtime_multiplier
        policy_before = _loan_policy(serializer.instance)
        notify_before = _notify_flags(serializer.instance)
        with transaction.atomic():
            company = serializer.save()
            if company.overtime_multiplier != before:
                # calculated runs must be calculated again; approved and locked runs keep their saved payslips
                payroll_services.invalidate_from(company, date(2000, 1, 1))
                audit.record(self.request, AuditLog.Action.OT_RATE_CHANGED,
                             detail=f'Overtime multiplier changed from {before} to {company.overtime_multiplier}')
            if _notify_flags(company) != notify_before:
                audit.record(self.request, AuditLog.Action.NOTIFY_CHANGED, detail=_notify_text(company))
            if _loan_policy(company) != policy_before:
                audit.record(self.request, AuditLog.Action.LOAN_POLICY_CHANGED,
                             detail=_loan_policy_text(company))


class BranchViewSet(TenantQuerysetMixin, ModelViewSet):
    queryset = Branch.objects.all()
    serializer_class = BranchSerializer
    permission_classes = [IsAuthenticated, HasCompany, CanManage]
