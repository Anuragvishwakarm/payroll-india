from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit import services as audit
from apps.audit.models import AuditLog
from apps.core.permissions import HasCompany, NotEmployeeRole
from apps.payroll.models import PayrollRun

from . import exports

Action = AuditLog.Action
XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
TEXT = 'text/plain; charset=utf-8'

RUN_REPORTS = {   # url name -> (audit action, builder, content type)
    'pf-ecr': (Action.PF_ECR, exports.pf_ecr, TEXT),
    'esi-return': (Action.ESI_RETURN, exports.esi_return, XLSX),
    'pt-challan': (Action.PT_CHALLAN, exports.pt_challan, XLSX),
    'variance': (Action.VARIANCE_REPORT, exports.variance, XLSX),
    'lwf-statement': (Action.LWF_STATEMENT, exports.lwf_statement, XLSX),
}


def _deliver(request, audit_action, build, content_type, run=None):
    """build() -> (bytes, file name, record count). Written to the audit log before anything is served."""
    try:
        content, filename, count = build()
    except exports.ExportError as exc:
        raise ValidationError(exc.problems)
    audit.record(request, audit_action, run=run, count=count, file_name=filename, content=content)
    response = HttpResponse(content, content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    response['Cache-Control'] = 'no-store'
    return response


class ReportView(APIView):
    """HR, finance and company admin only; employees get 403."""
    permission_classes = [IsAuthenticated, HasCompany, NotEmployeeRole]


class RunReportView(ReportView):
    report = None

    def get(self, request, run_id):
        action, build, content_type = RUN_REPORTS[self.report]
        run = get_object_or_404(PayrollRun, pk=run_id, company=request.user.company)
        return _deliver(request, action, lambda: build(run), content_type, run)


def _int_param(request, name, low, high):
    try:
        value = int(request.query_params.get(name, ''))
    except ValueError:
        raise ValidationError(f'{name} is required and must be a whole number.')
    if not low <= value <= high:
        raise ValidationError(f'{name} must be between {low} and {high}.')
    return value


class TdsReturnView(ReportView):
    def get(self, request):
        tax_year = _int_param(request, 'tax_year', 2025, 2100)
        quarter = _int_param(request, 'quarter', 1, 4)
        company = request.user.company
        return _deliver(request, Action.TDS_RETURN, lambda: exports.tds_return(company, tax_year, quarter), XLSX)