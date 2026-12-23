"""Statutory bonus (Payment of Bonus Act): a yearly run that works out each employee's bonus from the approved
payslips of the financial year and posts it as Bonus adjustments in a chosen month."""
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
import calendar

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.employees.models import Employee
from apps.salary.models import SalaryComponent

from . import services
from .models import BonusLine, BonusRun, PayrollAdjustment, PayrollRun, Payslip, PayslipLine

ZERO = Decimal('0')
Status = BonusRun.Status
CLOSED_RUN = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)
MAX_RATE = Decimal('20')


class BonusError(Exception):
    """A problem a person must fix before the bonus run can move on."""


def paise(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def fy_label(fy_start):
    return f'{fy_start}-{str(fy_start + 1)[-2:]}'


def fy_months(fy_start):
    """The 12 first-of-month dates of April fy_start to March fy_start + 1."""
    return [date(fy_start + (3 + i) // 12, (3 + i) % 12 + 1, 1) for i in range(12)]


def month_wage(wage, paid_days, month_days, ceiling, limit):
    """(wage counted for bonus this month, above the eligibility limit).
    `wage` is the month's basic + DA already prorated by paid days. The ceiling is prorated the same way and
    the eligibility limit is compared on the full-month wage (half a paisa of rounding is allowed for)."""
    wage, paid_days = Decimal(wage), Decimal(paid_days)
    if paid_days <= 0 or wage <= 0:
        return ZERO, False
    factor = paid_days / Decimal(month_days)
    if wage > Decimal(limit) * factor + Decimal('0.01'):
        return ZERO, True
    return min(wage, Decimal(ceiling) * factor), False


def employed_in(employee, month):
    month_end = month.replace(day=calendar.monthrange(month.year, month.month)[1])
    return employee.date_of_joining <= month_end and (employee.date_of_exit is None or employee.date_of_exit >= month)


def check_pay_month(company_id, pay_month):
    if PayrollRun.objects.filter(company_id=company_id, month=pay_month, status__in=CLOSED_RUN).exists():
        raise BonusError('Payroll for the payment month is already approved. Choose a later month.')


def _locked(run):
    return BonusRun.objects.select_for_update().get(pk=run.pk)


def _payable(run):
    lines = list(run.lines.filter(included=True, amount__gt=0).values_list('amount', flat=True))
    return len(lines), sum(lines, ZERO)


@transaction.atomic
def calculate(run):
    """Work out every employee's bonus again from the approved payslips. Replaces earlier lines."""
    run = _locked(run)
    if run.status == Status.POSTED:
        raise BonusError('This bonus run is already posted.')
    check_pay_month(run.company_id, run.pay_month)
    months = fy_months(run.fy_start)
    codes = set(SalaryComponent.objects.filter(
        company_id=run.company_id,
        category__in=[SalaryComponent.Category.BASIC, SalaryComponent.Category.DA]).values_list('code', flat=True))
    if not codes:
        raise BonusError('No Basic or Dearness allowance salary components are defined.')
    slips = list(Payslip.objects.filter(company_id=run.company_id, run__month__in=months,
                                        run__status__in=CLOSED_RUN)
                 .values('id', 'employee_id', 'paid_days', 'month_days'))
    if not slips:
        raise BonusError('There are no approved payroll runs in this financial year yet.')
    wages = dict(PayslipLine.objects.filter(
        company_id=run.company_id, payslip__run__month__in=months, payslip__run__status__in=CLOSED_RUN,
        kind=PayslipLine.Kind.EARNING, code__in=codes,
    ).values('payslip_id').annotate(total=Sum('amount')).values_list('payslip_id', 'total'))

    acc = defaultdict(lambda: {'base': ZERO, 'days': ZERO, 'months': 0, 'over': 0})
    for s in slips:
        counted, over = month_wage(wages.get(s['id'], ZERO), s['paid_days'], s['month_days'],
                                   run.wage_ceiling, run.eligibility_limit)
        a = acc[s['employee_id']]
        if over:
            a['over'] += 1
        elif counted > 0:
            a['base'] += counted
            a['days'] += s['paid_days']
            a['months'] += 1

    employees = Employee.objects.filter(company_id=run.company_id, id__in=list(acc)).in_bulk()
    lines = []
    for emp_id, a in acc.items():
        emp = employees[emp_id]
        included, reason, calc = True, '', ZERO
        if a['months'] == 0:
            included = False
            reason = ('Wages are above the eligibility limit in every month.' if a['over']
                      else 'No basic or DA wages in the year.')
        elif a['days'] < run.min_days:
            included = False
            reason = f"Paid for {a['days']} days; at least {run.min_days} are needed."
        else:
            calc = paise(a['base'] * run.rate / 100)
            if a['over']:
                reason = f"{a['over']} month(s) with wages above the limit were not counted."
        amount = calc if included else ZERO
        if included and not employed_in(emp, run.pay_month):
            included, amount = False, ZERO
            reason = 'Not employed in the payment month. Pay it in the final settlement.'
        lines.append(BonusLine(company_id=run.company_id, run=run, employee=emp, months_counted=a['months'],
                               paid_days=a['days'], wage_base=paise(a['base']), calculated_amount=calc,
                               amount=amount, included=included, reason=reason))
    lines.sort(key=lambda l: l.employee.employee_code)
    run.lines.all().delete()
    BonusLine.objects.bulk_create(lines)
    run.status, run.calculated_at = Status.CALCULATED, timezone.now()
    run.save()
    count, total = _payable(run)
    return run, count, total


@transaction.atomic
def change_line(run, line_id, amount=None, included=None):
    run = _locked(run)
    if run.status != Status.CALCULATED:
        raise BonusError('Only a calculated run can be edited.')
    line = run.lines.select_related('employee').filter(pk=line_id).first()
    if line is None:
        raise BonusError('That line is not in this run.')
    if amount is not None:
        if amount < 0:
            raise BonusError('The amount cannot be negative.')
        if amount > paise(line.wage_base * MAX_RATE / 100):
            raise BonusError(f'Bonus cannot be more than {MAX_RATE}% of the wages counted ({line.wage_base}).')
        line.amount = paise(amount)
    if included is not None:
        line.included = included
    if line.included and line.amount > 0 and not employed_in(line.employee, run.pay_month):
        raise BonusError('This employee is not employed in the payment month. Pay it in the final settlement.')
    line.save()
    return line


@transaction.atomic
def post(run, user):
    """Make a taxable Bonus adjustment for every included line. Done once per run."""
    run = _locked(run)
    if run.status != Status.CALCULATED:
        raise BonusError('Only a calculated run can be posted.')
    check_pay_month(run.company_id, run.pay_month)
    months = fy_months(run.fy_start)
    if PayrollRun.objects.filter(company_id=run.company_id, month__in=months, updated_at__gt=run.calculated_at).exists():
        raise BonusError('Payroll for this financial year changed after the bonus was calculated. Calculate it again.')
    lines = list(run.lines.select_related('employee').filter(included=True, amount__gt=0))
    if not lines:
        raise BonusError('There is no bonus to post.')
    away = [l.employee.employee_code for l in lines if not employed_in(l.employee, run.pay_month)]
    if away:
        raise BonusError('Not employed in the payment month: ' + ', '.join(away[:10]) + '. Exclude them and pay in the final settlement.')
    note = f'Statutory bonus FY {fy_label(run.fy_start)}'
    total = ZERO
    for line in lines:
        adj = PayrollAdjustment.objects.create(company_id=run.company_id, employee=line.employee, month=run.pay_month,
                                               kind=PayrollAdjustment.Kind.BONUS, amount=line.amount,
                                               is_taxable=True, note=note)
        BonusLine.objects.filter(pk=line.pk).update(adjustment_ref=adj.id)
        total += line.amount
    services.invalidate_run(run.company_id, run.pay_month)
    run.status, run.posted_by, run.posted_at = Status.POSTED, user, timezone.now()
    run.save()
    return run, len(lines), total


@transaction.atomic
def delete_run(run):
    run = _locked(run)
    if run.status == Status.POSTED:
        raise BonusError('A posted bonus run cannot be deleted. Remove its Bonus adjustments in Payroll > Adjustments.')
    run.delete()