from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.db.models import Q
from django.utils import timezone

from apps.attendance.models import LeaveBalance
from apps.attendance.services import leave_year_for
from apps.compliance import services as rules
from apps.compliance.services import RuleNotFound
from apps.employees.models import Employee
from apps.payroll import loans as loan_services
from apps.payroll import bonus as bonus_svc
from apps.payroll import lwf as lwf_svc
from apps.payroll.models import LWFRule
from apps.payroll.models import (ArrearsLine, ArrearsStatement, BonusLine, BonusRun, PayrollRun, Payslip,
                                 PayslipLine)
from apps.salary.models import EmployeeSalary, SalaryComponent
from apps.salary.services import build_breakdown
from apps.taxation import calculator as tax_calc
from apps.taxation import services as tax_services

from . import calculator as calc
from .models import Settlement, SettlementItem, SettlementLine

ZERO = Decimal('0')
Status = Settlement.Status
Kind = SettlementItem.Kind
FINAL_RUN = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)
EDITABLE = (Status.DRAFT, Status.CALCULATED)


class SettlementError(Exception):
    """A problem a person must fix before the settlement can move on."""


def _locked(settlement):
    return (Settlement.objects.select_for_update(of=('self',))
            .select_related('employee', 'company').get(pk=settlement.pk))


def _wages(employee, exit_date):
    """(monthly basic + DA, monthly gross, salary revision) as they stand on the exit date."""
    revisions = [r for r in (EmployeeSalary.objects.filter(employee=employee).select_related('structure')
                             .prefetch_related('structure__lines__component'))
                 if r.effective_from <= exit_date]
    if not revisions:
        raise SettlementError('No salary is effective on the exit date.')
    salary = max(revisions, key=lambda r: r.effective_from)
    structure_lines = list(salary.structure.lines.all())
    try:
        amounts = build_breakdown(salary.annual_ctc, structure_lines)
    except ValueError as exc:
        raise SettlementError(str(exc))
    wages = sum((amounts[l.component.code] for l in structure_lines if l.component.is_wage), ZERO)
    gross = sum((amounts[l.component.code] for l in structure_lines), ZERO)
    return wages, gross, salary


def _leave_available(employee, exit_date):
    balances = LeaveBalance.objects.filter(
        employee=employee, leave_year=leave_year_for(exit_date), leave_type__is_encashable=True,
        leave_type__is_paid=True, leave_type__is_active=True)
    return sum((max(ZERO, b.available) for b in balances), ZERO)


BONUS_RATE, BONUS_CEILING, BONUS_LIMIT, BONUS_MIN_DAYS = Decimal('8.33'), Decimal('7000'), Decimal('21000'), 30


def _fy_start(day):
    return day.year if day.month >= 4 else day.year - 1


def _bonus(s, emp, exit_date, final_month, warnings):
    """(earning row or None, details) for the statutory bonus of the financial year of the exit, up to the final
    month. The rate and limits come from the company's bonus run for that year (or its latest run); with no run
    the statutory minimum applies. HR can set the amount with bonus_override. Bonus already posted for the year
    is taken off, so nothing is paid twice."""
    fy = _fy_start(exit_date)
    label = bonus_svc.fy_label(fy)
    run = (BonusRun.objects.filter(company_id=s.company_id, fy_start=fy).first()
           or BonusRun.objects.filter(company_id=s.company_id).order_by('-fy_start').first())
    if run is not None:
        rate, ceiling, limit, min_days = run.rate, run.wage_ceiling, run.eligibility_limit, run.min_days
        basis = f'the bonus run of FY {bonus_svc.fy_label(run.fy_start)}'
    else:
        rate, ceiling, limit, min_days = BONUS_RATE, BONUS_CEILING, BONUS_LIMIT, BONUS_MIN_DAYS
        basis = 'the statutory minimum, as the company has no bonus run'
    codes = set(SalaryComponent.objects.filter(
        company_id=s.company_id,
        category__in=[SalaryComponent.Category.BASIC, SalaryComponent.Category.DA]).values_list('code', flat=True))
    months = [m for m in bonus_svc.fy_months(fy) if m <= final_month]
    slips = list(Payslip.objects.filter(company_id=s.company_id, employee=emp, run__month__in=months,
                                        run__status__in=FINAL_RUN).values('id', 'paid_days', 'month_days'))
    wages = dict(PayslipLine.objects.filter(
        payslip_id__in=[x['id'] for x in slips], kind=PayslipLine.Kind.EARNING, code__in=codes,
    ).values('payslip_id').annotate(total=Sum('amount')).values_list('payslip_id', 'total'))
    base, days, over = ZERO, ZERO, 0
    for x in slips:
        counted, high = bonus_svc.month_wage(wages.get(x['id'], ZERO), x['paid_days'], x['month_days'], ceiling, limit)
        if high:
            over += 1
        elif counted > 0:
            base += counted
            days += x['paid_days']
    base = calc.paise(base)

    calculated = ZERO
    if base <= 0:
        warnings.append(f'No bonus wages (basic and DA within the limit) were found for FY {label}, so no bonus is worked out.')
    elif days < min_days:
        warnings.append(f'Statutory bonus is not payable: paid for {days} days in FY {label}, at least {min_days} are needed.')
    else:
        calculated = calc.paise(base * rate / 100)
        if over:
            warnings.append(f'{over} month(s) with wages above the bonus eligibility limit were not counted.')
    already = (BonusLine.objects.filter(
        company_id=s.company_id, employee=emp, run__fy_start=fy, run__status=BonusRun.Status.POSTED,
        included=True, amount__gt=0, adjustment_ref__isnull=False).aggregate(total=Sum('amount'))['total'] or ZERO)

    if s.bonus_override is not None:
        if s.bonus_override > calc.paise(base * bonus_svc.MAX_RATE / 100):
            raise SettlementError(f'Bonus cannot be more than {bonus_svc.MAX_RATE}% of the wages counted ({base}).')
        payable = s.bonus_override
    else:
        payable = max(ZERO, calculated - already)

    if BonusRun.objects.filter(company_id=s.company_id).exists():
        prior = fy - 1
        worked = Payslip.objects.filter(company_id=s.company_id, employee=emp, run__status__in=FINAL_RUN,
                                        run__month__in=bonus_svc.fy_months(prior)).exists()
        paid = BonusLine.objects.filter(company_id=s.company_id, employee=emp, run__fy_start=prior,
                                        run__status=BonusRun.Status.POSTED, amount__gt=0,
                                        adjustment_ref__isnull=False).exists()
        if worked and not paid:
            warnings.append(f'No bonus was paid to this employee for FY {bonus_svc.fy_label(prior)}. '
                            'If it is due, add it as a manual earning.')

    info = {'fy': label, 'rate': rate, 'basis': basis, 'wage_base': base, 'paid_days': days,
            'calculated': calculated, 'already_paid': already, 'override': s.bonus_override, 'payable': payable}
    if payable <= 0:
        return None, info
    if s.bonus_override is not None:
        note = 'Amount set by HR'
    else:
        note = f'FY {label}: {base} x {rate}%' + (f', less {already} already paid' if already else '')
        warnings.append(f'Statutory bonus is worked out at {rate}% using {basis}. '
                        'Enter the bonus amount in the inputs to change it.')
    if s.exit_reason == Settlement.ExitReason.TERMINATION:
        warnings.append('Statutory bonus is not payable to an employee dismissed for fraud, riotous or violent '
                        'behaviour, theft or sabotage (Payment of Bonus Act, section 9). Enter 0 as the bonus '
                        'amount if this applies.')
    return (Kind.EARNING, 'BONUS', 'Statutory bonus', payable, payable, note[:255]), info


def _lwf(emp, final_month, slip, warnings):
    """(deduction row or None, details). Labour Welfare Fund is taken through the monthly payroll; it is added
    here only when it is due for the final month and the final payslip does not already have it."""
    if any(l.kind == Kind.DEDUCTION and l.code == 'LWF' for l in slip.lines.all()):
        return None, {'source': 'final payslip'}
    gross = slip.gross_earnings
    if gross <= 0:
        return None, {}
    import calendar
    month_end = final_month.replace(day=calendar.monthrange(final_month.year, final_month.month)[1])
    state = emp.work_state
    rule = lwf_svc.due(lwf_svc.active_rules(emp.company_id, final_month), state, gross, month_end)
    if rule is None or rule.employee_amount <= 0:
        return None, {}
    info = {'state': state, 'employee_amount': rule.employee_amount, 'employer_amount': rule.employer_amount,
            'rule': rule.id}
    warnings.append(f'Labour welfare fund of {rule.employee_amount} for {state} is deducted here, as the '
                    f'{final_month:%B %Y} payslip does not include it. The employer share of '
                    f'{rule.employer_amount} is not part of this settlement.')
    return (Kind.DEDUCTION, 'LWF', 'Labour welfare fund', rule.employee_amount, ZERO, f'{state}, {final_month:%B %Y}'), info


def _arrears(emp, warnings):
    """(earning rows, statement ids) for the employee's calculated arrears statements that are not posted yet."""
    rows, ids = [], []
    statements = (ArrearsStatement.objects.filter(company_id=emp.company_id, employee=emp)
                  .select_related('revision').order_by('revision__effective_from'))
    for st in statements:
        start = f'{st.revision.effective_from:%d-%m-%Y}'
        if st.status == ArrearsStatement.Status.DRAFT:
            warnings.append(f'Arrears for the salary revision from {start} are not calculated yet. '
                            'Calculate them under Arrears if they are due.')
            continue
        if st.status != ArrearsStatement.Status.CALCULATED:
            continue   # posted: already paid through payroll
        months = list(st.lines.values_list('month', flat=True))
        if PayrollRun.objects.filter(company_id=emp.company_id, month__in=months,
                                     updated_at__gt=st.calculated_at).exists():
            raise SettlementError(f'Arrears for the salary revision from {start} are out of date. '
                                  'Open Arrears and calculate them again.')
        included = st.lines.filter(included=True, amount__gt=0)
        total = included.aggregate(total=Sum('amount'))['total'] or ZERO
        if total > 0:
            rows.append((Kind.EARNING, 'ARREARS', f'Arrears (revision from {start})', total, total,
                         f'{included.count()} month(s)'))
            ids.append(st.id)
    return rows, ids


def _post_arrears(s, user):
    """Approval pays the arrears through the settlement, so those statements become posted."""
    ids = (s.details or {}).get('arrears_statements') or []
    if not ids:
        return
    done = ArrearsStatement.objects.filter(
        pk__in=ids, employee_id=s.employee_id, status=ArrearsStatement.Status.CALCULATED,
    ).update(status=ArrearsStatement.Status.POSTED, posted_by=user, posted_at=timezone.now(),
             updated_at=timezone.now())
    if done != len(ids):
        raise SettlementError('Arrears changed after the settlement was calculated. Recalculate first.')


def _release_arrears(s):
    ids = (s.details or {}).get('arrears_statements') or []
    if ids:
        ArrearsStatement.objects.filter(
            pk__in=ids, employee_id=s.employee_id, status=ArrearsStatement.Status.POSTED, adjustment_ref__isnull=True,
        ).update(status=ArrearsStatement.Status.CALCULATED, posted_by=None, posted_at=None, updated_at=timezone.now())


def _pay_inputs_changed(s, after):
    """Arrears, bonus or the payroll of the financial year changed after the calculation."""
    fy = _fy_start(s.exit_date)
    company, employee = s.company_id, s.employee_id
    months = bonus_svc.fy_months(fy) + bonus_svc.fy_months(fy - 1)
    return (ArrearsStatement.objects.filter(company_id=company, employee_id=employee, updated_at__gt=after).exists()
            or ArrearsLine.objects.filter(company_id=company, statement__employee_id=employee,
                                          updated_at__gt=after).exists()
            or BonusRun.objects.filter(company_id=company, fy_start__in=[fy, fy - 1], updated_at__gt=after).exists()
            or BonusLine.objects.filter(company_id=company, employee_id=employee, updated_at__gt=after).exists()
            or LWFRule.objects.filter(company_id=company, updated_at__gt=after).exists()
            or PayrollRun.objects.filter(company_id=company, month__in=months)
            .filter(Q(calculated_at__gt=after) | Q(approved_at__gt=after)).exists())


def _final_payslip(settlement, final_month):
    run = PayrollRun.objects.filter(company=settlement.company, month=final_month, status__in=FINAL_RUN).first()
    if run is None:
        raise SettlementError(f'Approve the {final_month:%B %Y} payroll run first; the final salary is paid through it.')
    slip = (run.payslips.filter(employee=settlement.employee).select_related('tds_computation')
            .prefetch_related('lines').first())
    if slip is None:
        raise SettlementError(f'{settlement.employee} has no payslip in the {final_month:%B %Y} payroll run.')
    return slip


@transaction.atomic
def calculate_settlement(settlement):
    s = _locked(settlement)
    if s.status not in EDITABLE:
        raise SettlementError('This settlement is already approved. Reopen it before recalculating.')
    emp = s.employee
    exit_date = emp.date_of_exit
    if exit_date is None:
        raise SettlementError('Set the employee exit date before calculating the settlement.')
    if exit_date < emp.date_of_joining:
        raise SettlementError('The exit date is before the joining date.')
    final_month = exit_date.replace(day=1)
    try:
        rule = rules.get_settlement_rule(exit_date)
    except RuleNotFound as exc:
        raise SettlementError(str(exc))
    slip = _final_payslip(s, final_month)
    wages, monthly_gross, salary = _wages(emp, exit_date)

    warnings = []
    if wages <= 0:
        warnings.append('The salary has no basic or DA component, so gratuity and leave encashment are zero.')
    years, extra = calc.completed_service(emp.date_of_joining, exit_date)
    counted = calc.gratuity_years(years, extra, rule)
    lines = []   # (kind, code, name, amount, taxable amount, note)

    # Leave encashment
    available = _leave_available(emp, exit_date)
    days = calc.leave_days(available, s.leave_days_cap, s.leave_days_override)
    leave_pay = calc.leave_amount(days, wages, rule)
    leave_taxable = leave_pay - calc.leave_exempt(leave_pay, wages, rule)
    if leave_pay > 0:
        lines.append((Kind.EARNING, 'LEAVE_ENC', 'Leave encashment', leave_pay, leave_taxable,
                      f'{days} days x {wages} / {rule.leave_divisor}'))
        if s.leave_days_override is None:
            warnings.append(f'Leave encashment uses the full {available} day balance of the leave year; '
                            'use the days cap or override if the policy differs.')

    # Gratuity
    eligible = calc.gratuity_eligible(years, s.exit_reason, rule)
    statutory = calc.gratuity_statutory(wages, counted, rule) if eligible else ZERO
    if s.gratuity_override is not None:
        gratuity_pay = s.gratuity_override
    else:
        gratuity_pay = statutory
        if not eligible:
            warnings.append(f'Gratuity is not payable: {years} completed years of service, '
                            f'{rule.gratuity_min_years} needed.')
    if gratuity_pay > 0:
        taxable = gratuity_pay - calc.gratuity_exempt(gratuity_pay, statutory, rule)
        lines.append((Kind.EARNING, 'GRATUITY', 'Gratuity', gratuity_pay, taxable,
                      f'{counted} years x {wages} x {rule.gratuity_days} / {rule.gratuity_divisor}'))

    # Manual earnings
    for item in s.items.filter(kind=Kind.EARNING):
        lines.append((Kind.EARNING, 'MANUAL', item.name, item.amount,
                      item.amount if item.is_taxable else ZERO, item.note))

    # Statutory bonus for the financial year of the exit, and arrears not yet paid
    bonus_row, bonus_info = _bonus(s, emp, exit_date, final_month, warnings)
    if bonus_row:
        lines.append(bonus_row)
    arrears_rows, arrears_ids = _arrears(emp, warnings)
    lines.extend(arrears_rows)

    # Notice pay recovery
    unserved, notice_pay = calc.notice_recovery(s.notice_days_required, s.notice_days_served, monthly_gross, rule)
    if s.notice_waived:
        notice_pay = ZERO
    if notice_pay > 0:
        lines.append((Kind.DEDUCTION, 'NOTICE_REC', 'Notice pay recovery', notice_pay, ZERO,
                      f'{unserved} days x {monthly_gross} / {rule.notice_divisor}'))

    # Manual deductions
    for item in s.items.filter(kind=Kind.DEDUCTION):
        lines.append((Kind.DEDUCTION, 'MANUAL', item.name, item.amount, ZERO, item.note))

    # Outstanding loan and advance balance
    loan_balance, loan_note = loan_services.outstanding(emp.id)
    if loan_balance > 0:
        lines.append((Kind.DEDUCTION, 'LOAN_REC', 'Loan balance recovery', loan_balance, ZERO, loan_note))

    # Labour welfare fund, only when the final payroll did not take it
    lwf_row, lwf_info = _lwf(emp, final_month, slip, warnings)
    if lwf_row:
        lines.append(lwf_row)

    # Income tax: tax on the whole year with the settlement added, less tax already deducted
    taxable_total = sum((l[4] for l in lines if l[0] == Kind.EARNING), ZERO)
    gross = sum((l[3] for l in lines if l[0] == Kind.EARNING), ZERO)
    other_deductions = sum((l[3] for l in lines if l[0] == Kind.DEDUCTION), ZERO)
    try:
        ctx = tax_services.build_contexts(s.company, [emp], final_month)[emp.id]
    except RuleNotFound as exc:
        raise SettlementError(f'Income tax rules are not set up: {exc}')
    computation = getattr(slip, 'tds_computation', None)
    if computation is None:
        warnings.append('The final month payslip has no TDS computation, so earlier tax is not counted.')
    else:
        ctx.ytd_income += computation.taxable_income_month   # the final month counts as already paid
        ctx.ytd_tds += computation.tds_amount
    for line in slip.lines.all():
        if line.kind == 'deduction' and line.code == 'PF':
            ctx.ytd_pf += line.amount
        if line.kind == 'deduction' and line.code == 'PT':
            ctx.ytd_pt += line.amount
    outcome = tax_calc.compute_tds(ctx, final_month, taxable_total, [], [], ZERO, ZERO)
    warnings.extend(outcome.warnings)
    tds = min(outcome.tds, max(ZERO, gross - other_deductions))
    if tds < outcome.tds:
        warnings.append(f'TDS of {outcome.tds} is limited to the pay available ({tds}). The rest cannot be '
                        'recovered through this settlement.')
    if tds > 0:
        lines.append((Kind.DEDUCTION, 'TDS', 'Income tax (TDS)', tds, ZERO,
                      f'TY {outcome.details["tax_year"]}, {ctx.regime} regime'))

    deductions = sum((l[3] for l in lines if l[0] == Kind.DEDUCTION), ZERO)
    net = gross - deductions
    if net < 0:
        warnings.append(f'The deductions exceed the earnings: {-net} is recoverable from the employee.')

    s.lines.all().delete()
    SettlementLine.objects.bulk_create([
        SettlementLine(company=s.company, settlement=s, kind=k, code=code, name=name, amount=amount,
                       taxable_amount=taxable, note=note, order=i)
        for i, (k, code, name, amount, taxable, note) in enumerate(lines)])
    s.exit_date, s.final_month, s.final_payslip_ref = exit_date, final_month, slip.id
    s.gross_earnings, s.total_deductions, s.net_payable, s.taxable_total = gross, deductions, net, taxable_total
    s.warnings = warnings
    s.details = tax_services.json_safe({
        'monthly_wages': wages, 'monthly_gross': monthly_gross, 'service_years': years,
        'service_months': extra, 'gratuity_years': counted, 'gratuity_eligible': eligible,
        'leave_days': days, 'notice_days_unserved': unserved, 'notice_waived': s.notice_waived,
        'final_payslip_net': slip.net_pay, 'tax': outcome.details, 'bonus': bonus_info, 'arrears_statements': arrears_ids, 'lwf': lwf_info})
    s.rule_refs = {'settlement_rule': rule.id, 'salary_revision': salary.id, 'rules_as_of': str(exit_date),
                   **ctx.rule_refs}
    s.status, s.calculated_at = Status.CALCULATED, timezone.now()
    s.save()
    return s


def inputs_changed_since_calculation(s):
    after = s.calculated_at
    final_payslip_ok = Payslip.objects.filter(pk=s.final_payslip_ref, run__status__in=FINAL_RUN).exists()
    return (not final_payslip_ok
            or Employee.objects.filter(pk=s.employee_id, updated_at__gt=after).exists()
            or EmployeeSalary.objects.filter(employee_id=s.employee_id, created_at__gt=after).exists()
            or LeaveBalance.objects.filter(employee_id=s.employee_id, updated_at__gt=after).exists()
            or _pay_inputs_changed(s, after)
            or tax_services.inputs_changed(s.company, s.final_month, after))


@transaction.atomic
def approve_settlement(settlement, user):
    s = _locked(settlement)
    if s.status != Status.CALCULATED:
        raise SettlementError('Only a calculated settlement can be approved.')
    if inputs_changed_since_calculation(s):
        raise SettlementError('Employee, salary, leave, tax or payroll data changed after calculation. '
                              'Recalculate first.')
    _post_arrears(s, user)
    s.status, s.approved_by, s.approved_at = Status.APPROVED, user, timezone.now()
    s.save()
    return s


@transaction.atomic
def reopen_settlement(settlement):
    s = _locked(settlement)
    if s.status != Status.APPROVED:
        raise SettlementError('Only an approved settlement can be reopened.')
    _release_arrears(s)
    s.status, s.approved_by, s.approved_at = Status.CALCULATED, None, None
    s.save()
    return s


@transaction.atomic
def lock_settlement(settlement, user):
    s = _locked(settlement)
    if s.status != Status.APPROVED:
        raise SettlementError('Only an approved settlement can be locked.')
    s.status, s.locked_at = Status.LOCKED, timezone.now()
    Employee.objects.filter(pk=s.employee_id).update(status=Employee.Status.EXITED)
    loan_services.settle_loans(s.employee_id)
    s.save()
    return s


@transaction.atomic
def set_notice_waiver(settlement, waived, note=''):
    s = _locked(settlement)
    if s.status not in EDITABLE:
        raise SettlementError('This settlement is already approved. Reopen it first.')
    s.notice_waived, s.waiver_note = waived, note[:255]
    if s.status == Status.CALCULATED:
        s.status = Status.DRAFT      # the old result no longer matches the inputs
    s.save()
    return s


def invalidate(settlement):
    """An input changed: a calculated settlement must be recalculated before it can be approved."""
    return Settlement.objects.filter(pk=settlement.pk, status=Status.CALCULATED).update(status=Status.DRAFT)
