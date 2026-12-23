"""Employee loans and salary advances, recovered through payroll in equal monthly EMIs. Interest-free."""
from collections import defaultdict
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from .models import Loan, LoanInstallment, PayrollRun

ZERO = Decimal('0')
Status = Loan.Status
Inst = LoanInstallment.Status
CLOSED_RUN = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)


class LoanError(Exception):
    """A problem a person must fix before the loan can move on."""


def add_month(d, n=1):
    total = d.year * 12 + d.month - 1 + n
    return date(total // 12, total % 12 + 1, 1)


def split_emis(principal, count):
    """Equal EMIs in paise; the last one takes the rounding remainder."""
    base = (Decimal(principal) / count).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
    amounts = [base] * count
    amounts[-1] = Decimal(principal) - base * (count - 1)
    return amounts


def build_schedule(loan):
    LoanInstallment.objects.bulk_create([
        LoanInstallment(company_id=loan.company_id, loan=loan, month=add_month(loan.start_month, i), amount=amount)
        for i, amount in enumerate(split_emis(loan.principal, loan.installments))])


def check_open(company_id, start_month):
    if PayrollRun.objects.filter(company_id=company_id, month__gte=start_month, status__in=CLOSED_RUN).exists():
        raise LoanError('Payroll is already approved for that month or a later one. Choose a later first EMI month.')


def check_settlement(company_id, employee_id):
    from apps.settlements.models import Settlement   # imported here: settlements depends on payroll
    if Settlement.objects.filter(company_id=company_id, employee_id=employee_id,
                                 status__in=['approved', 'locked']).exists():
        raise LoanError('This employee has an approved settlement; loans can no longer change.')


def check_employee(employee):
    if employee.status == employee.Status.EXITED:
        raise LoanError('This employee has exited.')
    check_settlement(employee.company_id, employee.pk)


def _stale(company_id, employee_id, from_month):
    """The money changed: calculated runs from that month, and the employee's calculated settlement, go back to draft."""
    PayrollRun.objects.filter(company_id=company_id, month__gte=from_month,
                              status=PayrollRun.Status.CALCULATED).update(status=PayrollRun.Status.DRAFT)
    from apps.settlements.models import Settlement
    Settlement.objects.filter(company_id=company_id, employee_id=employee_id,
                              status='calculated').update(status='draft')


def _locked(loan):
    return Loan.objects.select_for_update(of=('self',)).select_related('employee').get(pk=loan.pk)


@transaction.atomic
def approve_loan(loan, user):
    loan = _locked(loan)
    if loan.status != Status.DRAFT:
        raise LoanError('Only a draft loan can be approved.')
    check_employee(loan.employee)
    check_open(loan.company_id, loan.start_month)
    check_policy(loan)
    loan.status, loan.approved_by, loan.approved_at = Status.APPROVED, user, timezone.now()
    loan.save()
    _stale(loan.company_id, loan.employee_id, loan.start_month)
    return loan


@transaction.atomic
def cancel_loan(loan):
    loan = _locked(loan)
    if loan.status == Status.APPROVED:
        if loan.schedule.filter(status=Inst.DEDUCTED).exists():
            raise LoanError('EMIs have already been deducted. Use "close" if the balance was paid outside payroll.')
        check_settlement(loan.company_id, loan.employee_id)
    elif loan.status != Status.DRAFT:
        raise LoanError('This loan is already closed or cancelled.')
    was_approved = loan.status == Status.APPROVED
    loan.status = Status.CANCELLED
    loan.save()
    if was_approved:
        _stale(loan.company_id, loan.employee_id, loan.start_month)
    return loan


@transaction.atomic
def close_loan(loan, note):
    """The balance was paid outside payroll."""
    loan = _locked(loan)
    note = (note or '').strip()
    if loan.status != Status.APPROVED:
        raise LoanError('Only an approved loan can be closed.')
    if not note:
        raise LoanError('Say how the balance was paid.')
    check_settlement(loan.company_id, loan.employee_id)
    loan.schedule.filter(status=Inst.SCHEDULED).update(status=Inst.SETTLED)
    loan.status, loan.closed_at, loan.close_note = Status.CLOSED, timezone.now(), note[:255]
    loan.save()
    _stale(loan.company_id, loan.employee_id, loan.start_month)
    return loan


@transaction.atomic
def skip_installment(loan, installment_id, reason):
    """Skip one EMI; an equal one is added after the last month so the whole principal is still recovered."""
    loan = _locked(loan)
    reason = (reason or '').strip()
    if loan.status != Status.APPROVED:
        raise LoanError('Only an approved loan can have an EMI skipped.')
    if not reason:
        raise LoanError('Give a reason for skipping this EMI.')
    check_settlement(loan.company_id, loan.employee_id)
    inst = loan.schedule.select_for_update().filter(pk=installment_id).first()
    if inst is None or inst.status != Inst.SCHEDULED:
        raise LoanError('Only a scheduled EMI can be skipped.')
    last = loan.schedule.order_by('-month').first()
    inst.status, inst.skip_reason = Inst.SKIPPED, reason[:255]
    inst.save()
    LoanInstallment.objects.create(company_id=loan.company_id, loan=loan, month=add_month(last.month),
                                   amount=inst.amount)
    _stale(loan.company_id, loan.employee_id, inst.month)
    return loan, inst


# ---- payroll
def _due(company_id, month):
    return (LoanInstallment.objects.filter(company_id=company_id, month=month, status=Inst.SCHEDULED,
                                           loan__status=Status.APPROVED).select_related('loan'))


def due_by_employee(company_id, month, employee_ids):
    """employee id -> (EMI total, note) for the run of `month`."""
    found = defaultdict(lambda: [ZERO, []])
    for inst in _due(company_id, month).filter(loan__employee_id__in=employee_ids):
        slot = found[inst.loan.employee_id]
        slot[0] += inst.amount
        slot[1].append(f'{inst.loan.get_kind_display()} of {inst.loan.principal}')
    return {emp: (amount, '; '.join(notes)[:255]) for emp, (amount, notes) in found.items()}


def mark_deducted(run):
    """Called when a run is approved: the EMIs on its payslips are now deducted."""
    slips = dict(run.payslips.values_list('employee_id', 'id'))
    due = list(_due(run.company_id, run.month).filter(loan__employee_id__in=list(slips)))
    by_employee = defaultdict(list)
    for inst in due:
        by_employee[inst.loan.employee_id].append(inst.id)
    for employee_id, ids in by_employee.items():   # update() leaves updated_at alone
        LoanInstallment.objects.filter(pk__in=ids).update(status=Inst.DEDUCTED, run_ref=run.id,
                                                          payslip_ref=slips[employee_id])
    for loan in Loan.objects.filter(pk__in={i.loan_id for i in due}, status=Status.APPROVED):
        if not loan.schedule.filter(status=Inst.SCHEDULED).exists():
            Loan.objects.filter(pk=loan.pk).update(status=Status.CLOSED, closed_at=timezone.now())


def release_run(run):
    """Called when an approved run is reopened: its EMIs go back to scheduled."""
    rows = LoanInstallment.objects.filter(company_id=run.company_id, run_ref=run.id, status=Inst.DEDUCTED)
    loan_ids = set(rows.values_list('loan_id', flat=True))
    if Loan.objects.filter(pk__in=loan_ids, schedule__status=Inst.SETTLED).exists():
        raise LoanError('A loan deducted in this run was closed or settled afterwards, so the run cannot be reopened.')
    rows.update(status=Inst.SCHEDULED, run_ref=None, payslip_ref=None)
    Loan.objects.filter(pk__in=loan_ids, status=Status.CLOSED).update(status=Status.APPROVED, closed_at=None)


# ---- settlement
def outstanding(employee_id):
    """(balance still to be recovered, note) over the employee's approved loans."""
    total, notes = ZERO, []
    seen = set()
    for inst in LoanInstallment.objects.filter(loan__employee_id=employee_id, loan__status=Status.APPROVED,
                                               status=Inst.SCHEDULED).select_related('loan'):
        total += inst.amount
        if inst.loan_id not in seen:
            seen.add(inst.loan_id)
            notes.append(f'{inst.loan.get_kind_display()} of {inst.loan.principal}')
    return total, '; '.join(notes)[:255]


def settle_loans(employee_id):
    """Called when a settlement is locked: whatever was left is now recovered, so the loans close."""
    ids = list(Loan.objects.filter(employee_id=employee_id, status=Status.APPROVED).values_list('pk', flat=True))
    LoanInstallment.objects.filter(loan_id__in=ids, status=Inst.SCHEDULED).update(status=Inst.SETTLED)
    Loan.objects.filter(pk__in=ids).update(status=Status.CLOSED, closed_at=timezone.now(),
                                           close_note='Recovered in the full and final settlement')


# ---- company loan policy
def monthly_salary(employee):
    """Monthly CTC of the employee's current salary revision: the latest one that has started, else the first."""
    from apps.salary.models import EmployeeSalary   # imported here: keeps this module light at start-up
    revisions = EmployeeSalary.objects.filter(company_id=employee.company_id, employee_id=employee.pk)
    current = (revisions.filter(effective_from__lte=timezone.localdate()).order_by('-effective_from').first()
               or revisions.order_by('effective_from').first())
    if current is None:
        return None
    return (Decimal(current.annual_ctc) / 12).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def policy_problems(company, employee, kind, principal, count, exclude_id=None, on_approval=False):
    """The company's loan policy (Organisation > Company). Returns {field: message}; empty when no limit is broken."""
    problems = {}
    principal = Decimal(principal)
    label = 'salary advance' if kind == Loan.Kind.ADVANCE else 'loan'
    cap = company.advance_max_amount if kind == Loan.Kind.ADVANCE else company.loan_max_amount
    if cap is not None and principal > cap:
        problems['principal'] = f'A {label} cannot be more than {cap:.2f} (company loan policy).'

    percent = company.loan_max_emi_percent
    if percent is not None and count and principal > 0:
        monthly = monthly_salary(employee)
        if monthly is None:
            problems['installments'] = 'The employee has no salary entered, so the EMI limit cannot be checked.'
        else:
            allowed = (monthly * percent / 100).quantize(Decimal('0.01'), rounding=ROUND_DOWN)
            emi = max(split_emis(principal, count))
            if emi > allowed:
                problems['installments'] = (
                    f'The EMI of {emi:.2f} is more than {percent:.2f}% of the monthly salary ({monthly:.2f}), '
                    f'which allows {allowed:.2f}. Use more EMIs or a smaller amount.')

    if company.loan_one_at_a_time:
        # while saving, a draft counts; at approval only other approved loans count, so two old drafts cannot block each other
        states = [Status.APPROVED] if on_approval else [Status.DRAFT, Status.APPROVED]
        others = Loan.objects.filter(company_id=company.pk, employee_id=employee.pk, status__in=states)
        if exclude_id is not None:
            others = others.exclude(pk=exclude_id)
        if others.exists():
            problems['employee'] = ('This employee already has an open loan or advance. Close or cancel it first '
                                    '(company loan policy).')
    return problems


def check_policy(loan):
    problems = policy_problems(loan.company, loan.employee, loan.kind, loan.principal, loan.installments,
                               exclude_id=loan.pk, on_approval=True)
    if problems:
        raise LoanError(' '.join(problems.values()))
