"""Upload many payroll adjustments for one month at once.

Every row follows the same rules as adding an adjustment by hand. All rows are checked first and nothing is
saved if any row is wrong. Call inside a transaction (the run row is locked)."""
import calendar
from decimal import Decimal, InvalidOperation

from apps.attendance.models import MonthlyAttendance
from apps.employees.models import Employee

from .models import PayrollAdjustment, PayrollRun

Kind = PayrollAdjustment.Kind
KINDS = {k.value for k in Kind}
DEDUCTIONS = (Kind.ADVANCE_RECOVERY, Kind.OTHER_DEDUCTION)
CLOSED = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)
MAX_AMOUNT = Decimal('9999999999.99')
CENT = Decimal('0.01')
YES = {'yes', 'y', 'true', '1', 'taxable'}
NO = {'no', 'n', 'false', '0', 'non-taxable', 'nontaxable'}


class BulkError(Exception):
    """The whole upload is refused (for example the month is already approved)."""


class BulkValidationError(Exception):
    def __init__(self, errors):
        super().__init__('Invalid rows')
        self.errors = errors   # {row number (from 1): [messages]}


def upload(company, month, rows, allow_duplicates=False):
    run = PayrollRun.objects.select_for_update().filter(company=company, month=month).first()
    if run and run.status in CLOSED:
        raise BulkError('Payroll for this month is already approved. Reopen the run first.')

    month_end = month.replace(day=calendar.monthrange(month.year, month.month)[1])
    codes = {str(r.get('employee_code', '')).strip() for r in rows}
    employees = {e.employee_code: e for e in Employee.objects.filter(company=company, employee_code__in=codes)}
    existing = {(a.employee_id, a.kind, a.amount)
                for a in PayrollAdjustment.objects.filter(company=company, month=month)}
    overtime_hours = dict(MonthlyAttendance.objects.filter(
        company=company, month=month, overtime_hours__gt=0).values_list('employee_id', 'overtime_hours'))

    errors, clean, warnings, seen = {}, [], [], set()
    for number, row in enumerate(rows, start=1):
        problems = []
        code = str(row.get('employee_code', '')).strip()
        employee = employees.get(code)
        if employee is None:
            problems.append('Unknown employee code.')
        elif employee.date_of_joining > month_end or (employee.date_of_exit and employee.date_of_exit < month):
            problems.append('This employee is not employed in this month.')

        kind = str(row.get('type', row.get('kind', ''))).strip().lower().replace(' ', '_').replace('-', '_')
        if kind not in KINDS:
            problems.append('Type must be one of: ' + ', '.join(sorted(KINDS)) + '.')

        amount = None
        try:
            amount = Decimal(str(row.get('amount', '')).replace(',', '').strip())
        except InvalidOperation:
            problems.append('Amount must be a number.')
        else:
            if not amount.is_finite() or amount <= 0 or amount > MAX_AMOUNT:
                problems.append('Amount must be more than 0.')
                amount = None
            elif amount != amount.quantize(CENT):
                problems.append('Amount can have at most 2 decimals.')
                amount = None

        raw_tax = str(row.get('taxable', '')).strip().lower()
        taxable = True if raw_tax in YES else False if raw_tax in NO else None
        if raw_tax and taxable is None:
            problems.append('Taxable must be yes or no, or left empty.')

        note = str(row.get('note', '')).strip()
        if len(note) > 255:
            problems.append('Note is longer than 255 characters.')

        if not problems:
            key = (employee.id, kind, amount)
            if not allow_duplicates and key in existing:
                problems.append('The same employee, type and amount already exist for this month. '
                                'Allow duplicates to add it again.')
            elif not allow_duplicates and key in seen:
                problems.append('The same employee, type and amount appear earlier in this file. '
                                'Allow duplicates to add it again.')
            seen.add(key)

        if problems:
            errors[number] = problems
            continue
        if kind in DEDUCTIONS:
            is_taxable = False   # recoveries are never taxable
        else:
            is_taxable = taxable if taxable is not None else kind != Kind.REIMBURSEMENT
        if kind == Kind.OVERTIME and employee.id in overtime_hours:
            warnings.append(f'Row {number} ({code}): attendance has {overtime_hours[employee.id]} overtime hours, so '
                            'overtime is paid from attendance and this adjustment will not be paid.')
        clean.append(PayrollAdjustment(company=company, employee=employee, month=month, kind=kind,
                                       amount=amount, is_taxable=is_taxable, note=note))

    if errors:
        raise BulkValidationError(errors)

    PayrollAdjustment.objects.bulk_create(clean)
    earnings = sum((a.amount for a in clean if a.kind not in DEDUCTIONS), Decimal('0'))
    deductions = sum((a.amount for a in clean if a.kind in DEDUCTIONS), Decimal('0'))
    return {'saved': len(clean), 'earnings': f'{earnings:.2f}', 'deductions': f'{deductions:.2f}',
            'warnings': warnings}