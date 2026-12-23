"""Employee self-service: the signed-in employee's own settlement, once it has been approved."""
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.permissions import HasCompany
from apps.taxation.self_service import HasEmployeeRecord

from . import exports
from .models import Settlement
from .views import Action, _deliver

PERMISSIONS = [IsAuthenticated, HasCompany, HasEmployeeRecord]


def _own_final_settlement(request):
    user = request.user
    return (Settlement.objects.filter(company=user.company, employee=user.employee_profile,
                                      status__in=exports.FINAL)
            .select_related('employee', 'company').prefetch_related('lines').first())


class MySettlementView(APIView):
    """A list with at most one entry, so the screen can tell "none yet" from an error."""
    permission_classes = PERMISSIONS

    def get(self, request):
        s = _own_final_settlement(request)
        if s is None:
            return Response([])
        return Response([{
            'id': s.id, 'status': s.status, 'exit_reason': s.exit_reason,
            'exit_reason_label': s.get_exit_reason_display(),
            'exit_date': str(s.exit_date) if s.exit_date else None,
            'gross_earnings': str(s.gross_earnings), 'total_deductions': str(s.total_deductions),
            'net_payable': str(s.net_payable), 'approved_at': s.approved_at, 'locked_at': s.locked_at,
            'lines': [{'kind': line.kind, 'code': line.code, 'name': line.name, 'amount': str(line.amount)}
                      for line in s.lines.all()]}])


class MySettlementStatementView(APIView):
    permission_classes = PERMISSIONS

    def get(self, request):
        s = _own_final_settlement(request)
        if s is None:
            raise NotFound('No approved settlement is available yet.')
        return _deliver(request, Action.SETTLEMENT_PDF, lambda: exports.statement_pdf(s), 'application/pdf', s)