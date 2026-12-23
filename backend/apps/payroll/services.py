import calendar
from collections import defaultdict
from datetime import date

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.attendance.models import MonthlyAttendance
from apps.compliance.services import RuleNotFound
from apps.employees.models import Employee
from apps.salary.models import EmployeeSalary
from apps.taxation import services as tax_services

from . import loans, lwf
from .engine import PayrollError, calculate_employee
from .models import LWFRule, PayrollAdjustment, PayrollRun, Payslip, PayslipLine

Status = PayrollRun.Status


def eligible_employees(company, month):
    month_end = month.replace(day=calendar.monthrange(month.year, month.month)[1])
    return (Employee.objects.filter(company=company, date_of_joining__lte=month_end)
            .filter(Q(date_of_exit__isnull=True) | Q(date_of_exit__gte=month))
            .select_related('branch').order_by('employee_code'))


def esi_period_start(month):
    """ESI contribution periods are April-September and October-March."""
    if 4 <= month.month <= 9:
        return date(month.year, 4, 1)
    return date(month.year if month.month >= 10 else month.year - 1, 10, 1)


def esi_covered_earlier(company, month):
    """Employees who already paid ESI earlier in this contribution period."""
    return set(PayslipLine.objects.filter(
        payslip__run__company=company, payslip__run__month__gte=esi_period_start(month),
        payslip__run__month__lt=month, payslip__run__status__in=[Status.APPROVED, Status.LOCKED],
        code='ESI', amount__gt=0,
    ).values_list('payslip__employee_id', flat=True))


def _locked(run):
    return PayrollRun.objects.select_for_update().get(pk=run.pk)


@transaction.atomic
def calculate_run(run):
    run = _locked(run)
    if run.status not in (Status.DRAFT, Status.CALCULATED):
        raise PayrollError('This run is already approved. Reopen it before recalculating.')

    employees = list(eligible_employees(run.company, run.month))
    attendance = {a.employee_id: a for a in
                  MonthlyAttendance.objects.filter(company=run.company, month=run.month)}
    revisions = defaultdict(list)
    for rev in (EmployeeSalary.objects.filter(company=run.company, employee__in=employees)
                .select_related('structure').prefetch_related('structure__lines__component')):
        revisions[rev.employee_id].append(rev)
    covered = esi_covered_earlier(run.company, run.month)
    adjustments = defaultdict(list)
    for adj in PayrollAdjustment.objects.filter(company=run.company, month=run.month, employee__in=employees):
        adjustments[adj.employee_id].append(adj)
    try:
        tds_contexts = tax_services.build_contexts(run.company, employees, run.month)
    except RuleNotFound as exc:
        raise PayrollError(f'Income tax rules are not set up: {exc}')

    loan_emis = loans.due_by_employee(run.company_id, run.month, [e.id for e in employees])
    lwf_rules = lwf.active_rules(run.company_id, run.month)
    run.payslips.all().delete()
    issues, built = [], []
    for employee in employees:
        try:
            result = calculate_employee(employee, run.month, attendance.get(employee.id),
                                        revisions[employee.id], employee.id in covered,
                                        tds_contexts.get(employee.id), adjustments[employee.id],
                                        loan_emi=loan_emis.get(employee.id), lwf=lwf_rules,
                                        overtime_multiplier=run.company.overtime_multiplier)
        except PayrollError as exc:
            issues.append({'employee_code': employee.employee_code, 'employee': employee.full_name,
                           'message': str(exc)})
            continue
        payslip = Payslip(
            company=run.company, run=run, employee=employee, month_days=result.month_days,
            paid_days=result.paid_days, lop_days=result.lop_days, gross_earnings=result.gross_earnings,
            total_deductions=result.total_deductions, net_pay=result.net_pay,
            employer_contributions=result.employer_contributions, warnings=result.warnings,
            rule_refs=result.rule_refs)
        built.append((payslip, result))

    Payslip.objects.bulk_create([p for p, _ in built])
    PayslipLine.objects.bulk_create([
        PayslipLine(company=run.company, payslip=p, kind=l.kind, code=l.code, name=l.name,
                    amount=l.amount, note=l.note, order=i)
        for p, r in built for i, l in enumerate(r.lines)])
    tax_services.save_computations(run, built)

    run.issues = issues
    run.status = Status.CALCULATED
    run.calculated_at = timezone.now()
    run.save()
    return run


def inputs_changed_since_calculation(run):
    after = run.calculated_at
    return (MonthlyAttendance.objects.filter(company=run.company, month=run.month, updated_at__gt=after).exists()
            or PayrollAdjustment.objects.filter(company=run.company, month=run.month, updated_at__gt=after).exists()
            or LWFRule.objects.filter(company=run.company, updated_at__gt=after).exists()
            or EmployeeSalary.objects.filter(company=run.company, created_at__gt=after).exists()
            or eligible_employees(run.company, run.month).filter(updated_at__gt=after).exists()
            or tax_services.inputs_changed(run.company, run.month, after))


@transaction.atomic
def approve_run(run, user):
    run = _locked(run)
    if run.status != Status.CALCULATED:
        raise PayrollError('Only a calculated run can be approved.')
    if run.issues:
        raise PayrollError(f'{len(run.issues)} employee(s) have unresolved issues. Fix them and recalculate.')
    if not run.payslips.exists():
        raise PayrollError('There are no payslips to approve.')
    if inputs_changed_since_calculation(run):
        raise PayrollError('Attendance, salary or employee data changed after calculation. Recalculate first.')
    loans.mark_deducted(run)
    run.status, run.approved_by, run.approved_at = Status.APPROVED, user, timezone.now()
    run.save()
    return run


@transaction.atomic
def reopen_run(run):
    run = _locked(run)
    if run.status != Status.APPROVED:
        raise PayrollError('Only an approved run can be reopened.')
    from apps.settlements.models import Settlement   # imported here: settlements depends on payroll
    if Settlement.objects.filter(company=run.company, final_month=run.month,
                                 status__in=['approved', 'locked']).exists():
        raise PayrollError('An approved settlement depends on this run. Reopen the settlement first.')
    try:
        loans.release_run(run)
    except loans.LoanError as exc:
        raise PayrollError(str(exc))
    run.status, run.approved_by, run.approved_at = Status.CALCULATED, None, None
    run.save()
    return run

@transaction.atomic
def lock_run(run, user):
    run = _locked(run)
    if run.status != Status.APPROVED:
        raise PayrollError('Only an approved run can be locked.')
    run.status, run.locked_at = Status.LOCKED, timezone.now()
    run.save()
    MonthlyAttendance.objects.filter(company=run.company, month=run.month).update(is_locked=True)
    return run
def invalidate_run(company, month):
    """An adjustment changed: a calculated run must be calculated again before it can be approved."""
    return PayrollRun.objects.filter(company=company, month=month, status=Status.CALCULATED).update(status=Status.DRAFT)


def invalidate_from(company, month):
    """A rule changed: calculated runs from that month on must be calculated again before they can be approved."""
    return PayrollRun.objects.filter(company=company, month__gte=month, status=Status.CALCULATED).update(status=Status.DRAFT)
