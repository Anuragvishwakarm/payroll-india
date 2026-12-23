"""Arrears of a salary revision. When a revision is entered after payroll was already approved for months it covers,
this works out how much more each of those months should have paid, from that month's approved payslip, and posts
the total as one taxable Arrears adjustment in a chosen month. Like other adjustments it carries no PF or ESI."""
import calendar
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.salary.models import EmployeeSalary
from apps.salary.services import build_breakdown

from . import services
from .bonus import employed_in
from .models import ArrearsLine, ArrearsStatement, PayrollAdjustment, PayrollRun, Payslip

ZERO = Decimal('0')
Status = ArrearsStatement.Status
CLOSED_RUN = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)


class ArrearsError(Exception):
    """A problem a person must fix before the arrears can move on."""


def paise(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def first_of(day):
    return day.replace(day=1)


def previous_revision(revision):
    return (EmployeeSalary.objects.filter(company_id=revision.company_id, employee_id=revision.employee_id,
                                          effective_from__lt=revision.effective_from)
            .select_related('structure').order_by('-effective_from').first())


def next_revision(revision):
    return (EmployeeSalary.objects.filter(company_id=revision.company_id, employee_id=revision.employee_id,
                                          effective_from__gt=revision.effective_from)
            .order_by('effective_from').first())


def monthly_pay(revision):
    """Total monthly salary of a revision, from its structure."""
    try:
        amounts = build_breakdown(revision.annual_ctc, revision.structure.lines.select_related('component'))
    except ValueError as exc:
        raise ArrearsError(f'The salary effective {revision.effective_from} cannot be worked out: {exc}')
    return sum(amounts.values(), ZERO)


def check_pay_month(company_id, pay_month):
    if PayrollRun.objects.filter(company_id=company_id, month=pay_month, status__in=CLOSED_RUN).exists():
        raise ArrearsError('Payroll for the payment month is already approved. Choose a later month.')


def revision_months(revision, pay_month):
    """First-of-month dates the arrears cover: from the revision's month up to the month before the payment month,
    and not into the month the next revision starts (that one has its own statement)."""
    following = next_revision(revision)
    stop = first_of(following.effective_from) if following else None
    months, m = [], first_of(revision.effective_from)
    while m < pay_month and (stop is None or m < stop):
        months.append(m)
        m = date(m.year + m.month // 12, m.month % 12 + 1, 1)
    return months


def _locked(statement):
    return ArrearsStatement.objects.select_for_update().get(pk=statement.pk)


def _payable(statement):
    amounts = list(statement.lines.filter(included=True, amount__gt=0).values_list('amount', flat=True))
    return len(amounts), sum(amounts, ZERO)


@transaction.atomic
def calculate(statement):
    """Work out the arrears again from the approved payslips. Replaces earlier lines."""
    st = _locked(statement)
    if st.status == Status.POSTED:
        raise ArrearsError('These arrears are already posted.')
    check_pay_month(st.company_id, st.pay_month)
    revision = EmployeeSalary.objects.select_related('structure').get(pk=st.revision_id)
    earlier = previous_revision(revision)
    if earlier is None:
        raise ArrearsError('This is the first salary of the employee, so there are no arrears.')
    old_pay, new_pay = monthly_pay(earlier), monthly_pay(revision)
    if new_pay <= old_pay:
        raise ArrearsError('The new salary is not higher than the earlier one. Arrears are only for increases; '
                           'recover any overpayment with a deduction adjustment.')
    months = revision_months(revision, st.pay_month)
    if not months:
        raise ArrearsError('The payment month must be after the month the revision starts.')
    slips = {s.run.month: s for s in Payslip.objects.filter(
        company_id=st.company_id, employee_id=st.employee_id, run__month__in=months, run__status__in=CLOSED_RUN
    ).select_related('run')}
    difference = new_pay - old_pay
    start_month = first_of(revision.effective_from)

    lines = []
    for m in months:
        days_in_month = calendar.monthrange(m.year, m.month)[1]
        base = dict(company_id=st.company_id, statement=st, month=m, old_monthly=old_pay, new_monthly=new_pay,
                    month_days=days_in_month)
        slip = slips.get(m)
        if slip is None:
            lines.append(ArrearsLine(paid_days=ZERO, calculated_amount=ZERO, amount=ZERO, included=False,
                                     reason='No approved payroll for this month.', **base))
            continue
        base['month_days'] = slip.month_days
        if revision.effective_from <= m and slip.created_at >= revision.created_at:
            lines.append(ArrearsLine(paid_days=slip.paid_days, calculated_amount=ZERO, amount=ZERO, included=False,
                                     reason='This month was calculated after the revision was entered, so it '
                                            'already paid the new salary.', **base))
            continue
        counted, reason = Decimal(slip.paid_days), ''
        if m == start_month and revision.effective_from.day > 1:
            from_day = days_in_month - revision.effective_from.day + 1
            counted = min(counted, Decimal(from_day))
            reason = f'The revision starts on {revision.effective_from:%d-%m-%Y}; only the days from then are counted.'
        if counted <= 0:
            lines.append(ArrearsLine(paid_days=ZERO, calculated_amount=ZERO, amount=ZERO, included=False,
                                     reason='No paid days to count in this month.', **base))
            continue
        calc = paise(difference * counted / Decimal(slip.month_days))
        lines.append(ArrearsLine(paid_days=counted, calculated_amount=calc, amount=calc, included=calc > 0,
                                 reason=reason, **base))
    st.lines.all().delete()
    ArrearsLine.objects.bulk_create(lines)
    st.status, st.calculated_at = Status.CALCULATED, timezone.now()
    st.save()
    count, total = _payable(st)
    return st, count, total


@transaction.atomic
def change_line(statement, line_id, amount=None, included=None):
    st = _locked(statement)
    if st.status != Status.CALCULATED:
        raise ArrearsError('Only a calculated statement can be edited.')
    line = st.lines.filter(pk=line_id).first()
    if line is None:
        raise ArrearsError('That line is not in this statement.')
    if amount is not None:
        if amount < 0:
            raise ArrearsError('The amount cannot be negative.')
        if amount > line.calculated_amount:
            raise ArrearsError(f'The amount cannot be more than the calculated arrears ({line.calculated_amount}).')
        line.amount = paise(amount)
    if included is not None:
        line.included = included
    if line.included and line.calculated_amount <= 0:
        raise ArrearsError('There are no arrears to pay for this month.')
    line.save()
    return line


@transaction.atomic
def post(statement, user):
    """Make one taxable Arrears adjustment for the included lines. Done once per statement."""
    st = _locked(statement)
    if st.status != Status.CALCULATED:
        raise ArrearsError('Only a calculated statement can be posted.')
    check_pay_month(st.company_id, st.pay_month)
    employee = st.employee
    if not employed_in(employee, st.pay_month):
        raise ArrearsError('The employee is not employed in the payment month. Pay it in the final settlement.')
    months = list(st.lines.values_list('month', flat=True))
    if PayrollRun.objects.filter(company_id=st.company_id, month__in=months,
                                 updated_at__gt=st.calculated_at).exists():
        raise ArrearsError('Payroll for these months changed after the arrears were calculated. Calculate again.')
    count, total = _payable(st)
    if count == 0 or total <= 0:
        raise ArrearsError('There are no arrears to post.')
    note = f'Arrears: salary revision from {st.revision.effective_from:%d-%m-%Y}'
    adjustment = PayrollAdjustment.objects.create(
        company_id=st.company_id, employee=employee, month=st.pay_month, kind=PayrollAdjustment.Kind.ARREARS,
        amount=total, is_taxable=True, note=note)
    services.invalidate_run(st.company_id, st.pay_month)
    st.status, st.posted_by, st.posted_at, st.adjustment_ref = Status.POSTED, user, timezone.now(), adjustment.id
    st.save()
    return st, count, total


@transaction.atomic
def delete_statement(statement):
    st = _locked(statement)
    if st.status == Status.POSTED:
        raise ArrearsError('Posted arrears cannot be deleted. Remove the Arrears adjustment in Payroll > Adjustments.')
    st.delete()