import hashlib

from .models import AuditLog


def record(request, action, run=None, payslip=None, count=0, file_name='', content=b'', settlement=None,
           employee=None, detail=''):
    """Write one audit entry for the signed-in user. Raises if it cannot, so no file is served unlogged."""
    user = request.user
    subject = payslip.employee if payslip else (settlement.employee if settlement else employee)
    return AuditLog.objects.create(
        company=user.company, user=user, username=user.get_username(), role=user.role, action=action,
        run_ref=run.id if run else None,
        run_month=run.month if run else (settlement.final_month if settlement else None),
        payslip_ref=payslip.id if payslip else None,
        settlement_ref=settlement.id if settlement else None,
        employee_code=subject.employee_code if subject else '',
        record_count=count, file_name=file_name, detail=detail[:255],
        sha256=hashlib.sha256(content).hexdigest() if content else '',
        ip_address=request.META.get('REMOTE_ADDR') or None,
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:255])