import calendar
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from apps.employees.models import Employee

from .models import Holiday, LeaveBalance, LeaveRequest, LeaveType, MonthlyAttendance

Status = LeaveRequest.Status


class LeaveError(Exception):
    pass


class BulkValidationError(Exception):
    def __init__(self, errors):
        super().__init__('Invalid rows')
        self.errors = errors


def leave_year_for(day):
    return day.year if day.month >= 4 else day.year - 1


def grant_leave_year(company, leave_year):
    """Create balances for the year: annual quota plus capped carry forward. Safe to re-run."""
    types = LeaveType.objects.filter(company=company, is_active=True, is_paid=True)
    employees = Employee.objects.filter(
        company=company, status__in=[Employee.Status.ACTIVE, Employee.Status.ON_NOTICE])
    created = 0
    for employee in employees:
        months = months_in_year(employee, leave_year)
        if months == 0:
            continue
        for leave_type in types:
            carry = Decimal('0')
            if leave_type.carry_forward_limit > 0:
                previous = LeaveBalance.objects.filter(
                    employee=employee, leave_type=leave_type, leave_year=leave_year - 1).first()
                if previous:
                    carry = max(Decimal('0'), min(previous.available, leave_type.carry_forward_limit))
            _, was_created = LeaveBalance.objects.get_or_create(
                company=company, employee=employee, leave_type=leave_type, leave_year=leave_year,
                defaults={'opening': carry, 'credited': prorate_quota(leave_type.annual_quota, months)})
            created += was_created
    return created


def _locked_leave(request_id):
    return (LeaveRequest.objects.select_for_update(of=('self',))
            .select_related('leave_type').get(pk=request_id))


def _locked_balance(leave):
    return (LeaveBalance.objects.select_for_update()
            .filter(employee_id=leave.employee_id, leave_type_id=leave.leave_type_id,
                    leave_year=leave_year_for(leave.from_date)).first())


def _decide(leave, status, user, note):
    leave.status = status
    leave.decided_by = user
    leave.decided_at = timezone.now()
    leave.decision_note = note[:255]
    leave.save()
    return leave


@transaction.atomic
def approve_leave(request_id, user, note=''):
    leave = _locked_leave(request_id)
    if leave.status != Status.PENDING:
        raise LeaveError('Only pending requests can be approved.')
    if leave.leave_type.is_paid:
        balance = _locked_balance(leave)
        available = balance.available if balance else Decimal('0')
        if available < leave.days:
            raise LeaveError(f'Insufficient {leave.leave_type.code} balance: '
                             f'{available} available, {leave.days} requested.')
        balance.used += leave.days
        balance.save(update_fields=['used', 'updated_at'])
    return _decide(leave, Status.APPROVED, user, note)


@transaction.atomic
def reject_leave(request_id, user, note=''):
    leave = _locked_leave(request_id)
    if leave.status != Status.PENDING:
        raise LeaveError('Only pending requests can be rejected.')
    return _decide(leave, Status.REJECTED, user, note)


@transaction.atomic
def cancel_leave(request_id, user, is_manager, note=''):
    leave = _locked_leave(request_id)
    if leave.status == Status.APPROVED:
        if not is_manager:
            raise LeaveError('Only HR can cancel an approved leave.')
        if leave.leave_type.is_paid:
            balance = _locked_balance(leave)
            if balance:
                balance.used -= leave.days
                balance.save(update_fields=['used', 'updated_at'])
    elif leave.status != Status.PENDING:
        raise LeaveError('This request can no longer be cancelled.')
    return _decide(leave, Status.CANCELLED, user, note)


def suggested_lop_days(employee, month):
    """LOP implied by approved unpaid leave in the month, to compare with uploaded attendance."""
    total = LeaveRequest.objects.filter(
        employee=employee, status=Status.APPROVED, leave_type__is_paid=False,
        from_date__year=month.year, from_date__month=month.month,
    ).aggregate(total=Sum('days'))['total']
    return total or Decimal('0')


@transaction.atomic
def bulk_upsert_attendance(company, month, rows):
    """All-or-nothing upload. Row numbers in errors start at 1."""
    month_days = calendar.monthrange(month.year, month.month)[1]
    month_end = month.replace(day=month_days)
    codes = [str(r.get('employee_code', '')).strip() for r in rows]
    employees = {e.employee_code: e for e in Employee.objects.filter(company=company, employee_code__in=codes)}
    existing = {a.employee_id: a for a in MonthlyAttendance.objects.filter(company=company, month=month)}

    errors, clean, seen = {}, [], set()
    for number, row in enumerate(rows, start=1):
        problems = []
        code = str(row.get('employee_code', '')).strip()
        employee = employees.get(code)
        if employee is None:
            problems.append('Unknown employee code.')
        elif code in seen:
            problems.append('Employee appears more than once.')
        else:
            if employee.date_of_joining > month_end:
                problems.append('Employee had not joined by this month.')
            if employee.date_of_exit and employee.date_of_exit < month:
                problems.append('Employee had already left before this month.')
            record = existing.get(employee.id)
            if record and record.is_locked:
                problems.append('Attendance for this month is locked.')
        seen.add(code)
        try:
            lop = Decimal(str(row.get('lop_days', 0)))
            overtime = Decimal(str(row.get('overtime_hours', 0)))
        except InvalidOperation:
            problems.append('lop_days and overtime_hours must be numbers.')
        else:
            if lop < 0 or lop > month_days or (lop * 2) % 1 != 0:
                problems.append(f'lop_days must be between 0 and {month_days}, in steps of 0.5.')
            if overtime < 0:
                problems.append('overtime_hours cannot be negative.')
        if problems:
            errors[number] = problems
        else:
            clean.append((employee, lop, overtime, str(row.get('remarks', ''))[:255]))

    if errors:
        raise BulkValidationError(errors)

    for employee, lop, overtime, remarks in clean:
        record = existing.get(employee.id)
        if record:
            record.lop_days, record.overtime_hours, record.remarks = lop, overtime, remarks
            record.save()
        else:
            MonthlyAttendance.objects.create(
                company=company, employee=employee, month=month,
                lop_days=lop, overtime_hours=overtime, remarks=remarks)
    return len(clean)


def working_dates(employee, start, end):
    """Dates from start to end (both included) that are neither a weekly off of the employee's branch
    nor a holiday (company-wide, or set for that branch). There is no sandwich rule."""
    weekly_offs = set(employee.branch.weekly_offs or [])
    holidays = set(
        Holiday.objects.filter(company_id=employee.company_id, date__range=(start, end))
        .filter(Q(branch__isnull=True) | Q(branch_id=employee.branch_id))
        .values_list('date', flat=True))
    days, day = [], start
    while day <= end:
        if day.weekday() not in weekly_offs and day not in holidays:
            days.append(day)
        day += timedelta(days=1)
    return days


# ---- leave entitlement pro-rating (joiners and leavers)
def months_in_year(employee, leave_year):
    """Months of the April-March leave year the employee is counted for. A joining month counts when the
    employee joined on or before the 15th; an exit month counts when the employee left on or after the 16th."""
    year_start, year_end = date(leave_year, 4, 1), date(leave_year + 1, 3, 31)
    joined, left = employee.date_of_joining, employee.date_of_exit
    if joined > year_end or (left is not None and left < year_start):
        return 0

    def slot(day):   # 0 = April ... 11 = March
        return (day.month - 4) % 12

    first = 0 if joined < year_start else slot(joined) + (0 if joined.day <= 15 else 1)
    last = 11 if left is None or left > year_end else slot(left) - (0 if left.day >= 16 else 1)
    return max(0, min(12, last - first + 1))


def prorate_quota(quota, months):
    """Annual quota x months / 12, to the nearest half day, never above the quota."""
    value = Decimal(quota) * months / 12
    half_days = (value * 2).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
    return min(Decimal(quota), half_days / 2)
