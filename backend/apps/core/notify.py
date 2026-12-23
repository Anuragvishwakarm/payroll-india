"""Email notices.

Each kind has its own switch on the company, all off until the company admin turns them on:
payslip ready, leave decided, approval needed. Mail goes out after the change is saved, in the same request,
and can never fail or block the action: a mail error is only written to the log.
The emails say that something is ready or waiting and link to the sign-in page. They carry no salary figures and
no attachments. They are written in English.
"""
import functools
import logging
from datetime import date

from django.conf import settings
from django.core.mail import send_mass_mail

from apps.accounts.models import User

log = logging.getLogger(__name__)
APPROVERS = (User.Role.COMPANY_ADMIN, User.Role.FINANCE)


def _safe(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception:
            log.exception('email notice %s failed', func.__name__)
            return 0
    return wrapper


def _text(value, fallback=''):
    if isinstance(value, date):
        return f'{value:%d %b %Y}'
    return str(value) if value else fallback


def _month_label(run):
    for field in ('month', 'period', 'pay_month'):
        value = getattr(run, field, None)
        if isinstance(value, date):
            return f'{value:%B %Y}'
    return 'the month'


def _deliver(users, subject, lines):
    """One message per person, sent over one connection. Returns how many were handed to the mail server."""
    messages, seen = [], set()
    link = settings.FRONTEND_URL.rstrip('/')
    for user in users:
        email = (user.email or '').strip()
        if not email or email.lower() in seen:
            continue
        seen.add(email.lower())
        name = user.get_full_name() or user.username
        body = f'Hello {name},\n\n' + '\n'.join(lines) + f'\n\nSign in to Payroll: {link}\n\nPayroll'
        messages.append((subject, body, None, [email]))
    if not messages:
        return 0
    try:
        send_mass_mail(messages, fail_silently=False)
    except Exception:
        log.exception('email notice not sent: %s', subject)
        return 0
    return len(messages)


@_safe
def payslips_ready(run):
    """The run was approved: every employee with a login and an email address is told."""
    company = run.company
    if not company.notify_payslip:
        return 0
    from apps.payroll.models import Payslip
    users = [p.employee.user for p in Payslip.objects.filter(run=run).select_related('employee__user')
             if p.employee.user_id and p.employee.user.is_active]
    label = _month_label(run)
    return _deliver(users, f'Your payslip for {label} is ready',
                    [f'Your payslip for {label} is now available.', 'Sign in to view and download it.'])


@_safe
def leave_decided(leave, approved, note=''):
    company = leave.employee.company
    user = leave.employee.user
    if not company.notify_leave or user is None or not user.is_active:
        return 0
    kind = getattr(getattr(leave, 'leave_type', None), 'name', '') or 'leave'
    start, end = _text(getattr(leave, 'from_date', '')), _text(getattr(leave, 'to_date', ''))
    when = f' from {start} to {end}' if start and end else ''
    word = 'approved' if approved else 'rejected'
    lines = [f'Your {kind} request{when} was {word}.']
    if str(note).strip():
        lines.append(f'Note: {str(note).strip()[:300]}')
    return _deliver([user], f'Your leave request was {word}', lines)


@_safe
def approval_needed(company, actor, what, detail):
    """Company admin and Finance users, except the person who made the change."""
    if not company.notify_approval:
        return 0
    users = User.objects.filter(company=company, is_active=True, role__in=APPROVERS)
    if actor is not None:
        users = users.exclude(pk=actor.pk)
    return _deliver(users, f'Approval needed: {what}', [detail, 'Sign in to review and approve it.'])


@_safe
def run_calculated(run, actor):
    if getattr(run, 'status', '') != 'calculated':
        return 0
    return approval_needed(run.company, actor, f'payroll run for {_month_label(run)}',
                           f'The payroll run for {_month_label(run)} is calculated and waiting for approval.')


@_safe
def settlement_calculated(settlement, actor):
    if getattr(settlement, 'status', '') != 'calculated':
        return 0
    return approval_needed(settlement.company, actor, 'full and final settlement',
                           f'The final settlement of {settlement.employee} is calculated and waiting for approval.')

@_safe
def bonus_calculated(run, actor):
    from apps.payroll import bonus
    return approval_needed(run.company, actor, 'statutory bonus',
                           f'The statutory bonus run for FY {bonus.fy_label(run.fy_start)} is calculated and waiting to be posted.')


@_safe
def arrears_calculated(statement, actor):
    return approval_needed(statement.company, actor, 'salary arrears',
                           f'Salary arrears of {statement.employee.employee_code} (revision from '
                           f'{statement.revision.effective_from:%d %b %Y}) are calculated and waiting to be posted.')


@_safe
def loan_requested(loan, actor):
    return approval_needed(loan.company, actor, 'loan or advance',
                           f'A {loan.kind} for {loan.employee.employee_code} is waiting for approval.')