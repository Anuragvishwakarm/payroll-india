import calendar
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from apps.compliance import services as rules
from apps.compliance.services import RuleNotFound
from apps.salary.services import build_breakdown
from apps.taxation import calculator as tax_calc

from .models import PayslipLine
from .lwf import due as lwf_due

ZERO = Decimal('0')
Kind = PayslipLine.Kind

# One-off payroll adjustments: kind -> (payslip line kind, line code, line name, taxable by default)
ADJUSTMENT_KINDS = {
    'bonus': (Kind.EARNING, 'BONUS', 'Bonus', True),
    'arrears': (Kind.EARNING, 'ARREARS', 'Arrears', True),
    'overtime': (Kind.EARNING, 'OVERTIME', 'Overtime', True),
    'reimbursement': (Kind.EARNING, 'REIMB', 'Reimbursement', False),
    'other_earning': (Kind.EARNING, 'OTHER_EARN', 'Other earning', True),
    'advance_recovery': (Kind.DEDUCTION, 'ADV_REC', 'Advance recovery', False),
    'other_deduction': (Kind.DEDUCTION, 'OTHER_DED', 'Other deduction', False),
}


class PayrollError(Exception):
    """A blocking problem for one employee (or one run) that a person must fix."""


def paise(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def nearest_rupee(value):
    return Decimal(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP)


def rupee_up(value):
    return Decimal(value).quantize(Decimal('1'), rounding=ROUND_CEILING)


@dataclass
class Line:
    kind: str
    code: str
    name: str
    amount: Decimal
    note: str = ''


@dataclass
class Result:
    month_days: int
    paid_days: Decimal
    lop_days: Decimal
    lines: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    rule_refs: dict = field(default_factory=dict)
    taxable_earnings: Decimal = ZERO
    tds_info: dict = field(default_factory=dict)

    def _total(self, kind):
        return sum((l.amount for l in self.lines if l.kind == kind), ZERO)

    @property
    def gross_earnings(self):
        return self._total(Kind.EARNING)

    @property
    def total_deductions(self):
        return self._total(Kind.DEDUCTION)

    @property
    def employer_contributions(self):
        return self._total(Kind.EMPLOYER)

    @property
    def net_pay(self):
        return self.gross_earnings - self.total_deductions


def _future_taxable(employee, month, revisions, last_month):
    """(month, recurring taxable pay) for each month after `month` until March or the exit date."""
    out = []
    for m in tax_calc.months_after(month, last_month):
        exit_date = employee.date_of_exit
        if exit_date and exit_date < m:
            break
        effective = [r for r in revisions if r.effective_from <= m]
        if not effective:
            break
        revision = max(effective, key=lambda r: r.effective_from)
        lines = list(revision.structure.lines.all())
        amounts = build_breakdown(revision.annual_ctc, lines)
        taxable = sum((amounts[l.component.code] for l in lines if l.component.is_taxable), ZERO)
        if exit_date and (exit_date.year, exit_date.month) == (m.year, m.month):
            taxable = paise(taxable * exit_date.day / calendar.monthrange(m.year, m.month)[1])
        out.append((m, taxable))
    return out


def calculate_employee(employee, month, attendance, revisions, esi_covered_before=False, tds=None,
                       adjustments=None, loan_emi=None, lwf=None, overtime_multiplier=None):
    """
    One employee, one month. Writes nothing. `month` is the 1st of the month,
    `revisions` is the employee's list of EmployeeSalary rows, `tds` is the employee's
    taxation TdsContext (None means no income tax is calculated).
    Rules are read as they stand on the last day of the month.
    """
    month_days = calendar.monthrange(month.year, month.month)[1]
    month_end = month.replace(day=month_days)

    start = max(employee.date_of_joining, month)
    end = min(employee.date_of_exit or month_end, month_end)
    if end < start:
        raise PayrollError('Employee is not employed in this month.')
    employed_days = (end - start).days + 1

    if attendance is None:
        raise PayrollError('Attendance for this month is missing.')
    if attendance.lop_days > employed_days:
        raise PayrollError(f'LOP days ({attendance.lop_days}) exceed the {employed_days} days employed this month.')

    paid_days = Decimal(employed_days) - attendance.lop_days
    factor = paid_days / Decimal(month_days)

    effective = [r for r in revisions if r.effective_from <= start]
    if not effective:
        raise PayrollError('No salary is effective for this employee.')
    salary = max(effective, key=lambda r: r.effective_from)

    result = Result(month_days=month_days, paid_days=paid_days, lop_days=attendance.lop_days)

    later = [r.effective_from for r in revisions if start < r.effective_from <= month_end]
    if later:
        result.warnings.append(
            f'Salary revised on {min(later):%d %b %Y}; this month uses the earlier salary. Handle arrears separately.')
    if attendance.overtime_hours < 0 or attendance.overtime_hours > 24 * month_days:
        raise PayrollError(f'Overtime hours ({attendance.overtime_hours}) are not possible in a month of '
                           f'{month_days} days. Correct the attendance.')
    if (overtime_multiplier is None and attendance.overtime_hours > 0
            and not any(a.kind == 'overtime' for a in adjustments or [])):
        result.warnings.append(f'{attendance.overtime_hours} overtime hours entered; add an Overtime adjustment if it is payable.')
    if employee.gender == 'O':
        result.warnings.append('Professional Tax slabs are defined for male and female; check PT for this employee.')

    try:
        structure_lines = list(salary.structure.lines.all())
        amounts = build_breakdown(salary.annual_ctc, structure_lines)
        pf_rule = rules.get_pf_rule(month_end)
        esi_rule = rules.get_esi_rule(month_end)
        labour_rule = rules.get_labour_code_rule(month_end)
    except (ValueError, RuleNotFound) as exc:
        raise PayrollError(str(exc))

    def add(kind, code, name, amount, note=''):
        if amount > 0:
            result.lines.append(Line(kind, code, name, amount, note))

    # Earnings, prorated by paid days
    earned_wages = earned_other = earned_taxable = ZERO
    for sl in structure_lines:
        comp = sl.component
        full = amounts[comp.code]
        amount = paise(full * factor)
        note = '' if factor == 1 else f'{full} x {paid_days}/{month_days} days'
        result.lines.append(Line(Kind.EARNING, comp.code, comp.name, amount, note))
        if comp.is_wage:
            earned_wages += amount
        else:
            earned_other += amount
        if comp.is_taxable:
            earned_taxable += amount
    gross = earned_wages + earned_other
    statutory = rules.statutory_wages(earned_wages, earned_other, month_end)  # 50% rule

    # Provident fund
    if employee.pf_applicable and statutory > 0:
        capped = min(statutory, pf_rule.wage_ceiling)
        base = statutory if employee.pf_on_full_wages else capped
        employer_total = nearest_rupee(base * (pf_rule.employer_epf_rate + pf_rule.employer_eps_rate) / 100)
        eps = nearest_rupee(capped * pf_rule.employer_eps_rate / 100)
        add(Kind.DEDUCTION, 'PF', 'Provident fund (employee)',
            nearest_rupee(base * pf_rule.employee_rate / 100), f'{pf_rule.employee_rate}% of {base}')
        add(Kind.EMPLOYER, 'EPF_ER', 'EPF (employer)', employer_total - eps)
        add(Kind.EMPLOYER, 'EPS_ER', 'EPS (employer)', eps)
        add(Kind.EMPLOYER, 'EDLI_ER', 'EDLI (employer)', nearest_rupee(capped * pf_rule.edli_rate / 100))
        add(Kind.EMPLOYER, 'PF_ADMIN', 'PF admin charges', nearest_rupee(capped * pf_rule.admin_rate / 100))

    # ESI: covered at or below the threshold, and for the rest of the contribution period
    if employee.esi_applicable and gross > 0 and (gross <= esi_rule.wage_threshold or esi_covered_before):
        add(Kind.DEDUCTION, 'ESI', 'ESI (employee)',
            rupee_up(gross * esi_rule.employee_rate / 100), f'{esi_rule.employee_rate}% of {gross}')
        add(Kind.EMPLOYER, 'ESI_ER', 'ESI (employer)', rupee_up(gross * esi_rule.employer_rate / 100))

    # Professional tax
    if employee.pt_applicable and gross > 0:
        add(Kind.DEDUCTION, 'PT', 'Professional tax',
            rules.professional_tax(employee.work_state, employee.gender, gross, month_end), employee.work_state)

    # Labour Welfare Fund: only in the due months of the rule the company entered for the employee's state.
    # Not part of PF, ESI, PT or TDS wages.
    lwf_applied = None
    if lwf and gross > 0:
        lwf_rule = lwf_due(lwf, employee.work_state, gross, month_end)
        if lwf_rule is not None:
            lwf_applied = lwf_rule.id
            add(Kind.DEDUCTION, 'LWF', 'Labour welfare fund', lwf_rule.employee_amount, employee.work_state)
            add(Kind.EMPLOYER, 'LWF_ER', 'Labour welfare fund (employer)', lwf_rule.employer_amount,
                employee.work_state)

    # One-off adjustments. Paid or recovered in full; not part of PF, ESI or PT wages; taxable earnings count
    # towards this month's TDS.
    adjustment_earnings = adjustment_taxable = ZERO

    # Overtime from the attendance hours: ordinary hourly rate (full-month basic + DA / days in the month / 8)
    # times the company multiplier. Paid in full as a taxable one-off earning; not part of PF, ESI or PT wages.
    auto_overtime = False
    if overtime_multiplier is not None and attendance.overtime_hours > 0:
        monthly_wage = sum((amounts[sl.component.code] for sl in structure_lines if sl.component.is_wage), ZERO)
        hourly = monthly_wage / Decimal(month_days) / Decimal(8)
        overtime_pay = paise(hourly * attendance.overtime_hours * overtime_multiplier)
        if overtime_pay > 0:
            auto_overtime = True
            add(Kind.EARNING, 'OVERTIME', 'Overtime', overtime_pay,
                f'{attendance.overtime_hours} hrs x {overtime_multiplier}x of basic + DA at {paise(hourly)}/hr')
            adjustment_earnings += overtime_pay
            adjustment_taxable += overtime_pay
            if any(a.kind == 'overtime' for a in adjustments or []):
                result.warnings.append(
                    'An Overtime adjustment was entered, but overtime is calculated from the attendance hours, so '
                    'the adjustment was not paid. Delete it, or set the overtime hours in attendance to 0 to pay '
                    'the adjustment instead.')
    grouped = {}
    for adj in adjustments or []:
        if auto_overtime and adj.kind == 'overtime':
            continue
        spec = ADJUSTMENT_KINDS.get(adj.kind)
        if spec is None:
            raise PayrollError(f'Unknown adjustment type: {adj.kind}.')
        taxable = bool(adj.is_taxable) and spec[0] == Kind.EARNING
        slot = grouped.setdefault((adj.kind, taxable), {'amount': ZERO, 'notes': []})
        slot['amount'] += adj.amount
        if adj.note:
            slot['notes'].append(adj.note)
    kind_order = list(ADJUSTMENT_KINDS)
    for (kind, taxable), slot in sorted(grouped.items(), key=lambda i: (kind_order.index(i[0][0]), not i[0][1])):
        line_kind, code, name, default_taxable = ADJUSTMENT_KINDS[kind]
        if line_kind == Kind.EARNING and taxable != default_taxable:
            name += ' (taxable)' if taxable else ' (non-taxable)'
        add(line_kind, code, name, slot['amount'], '; '.join(slot['notes'])[:255])
        if line_kind == Kind.EARNING:
            adjustment_earnings += slot['amount']
            if taxable:
                adjustment_taxable += slot['amount']
    if loan_emi and loan_emi[0] > 0:   # EMI of an approved loan or advance: not taxable, not part of PF/ESI/PT wages
        add(Kind.DEDUCTION, 'LOAN_EMI', 'Loan recovery', loan_emi[0], loan_emi[1])
    if result.net_pay < 0:
        raise PayrollError(f'Deductions of {result.total_deductions} are more than the earnings of '
                           f'{result.gross_earnings}. Reduce the adjustment deductions or skip the loan EMI.')

    # Income tax (TDS): projected annual tax less tax already deducted, spread over the remaining months
    if tds is not None:
        try:
            future = _future_taxable(employee, month, revisions, date(tds.tax_year + 1, 3, 1))
        except ValueError as exc:
            raise PayrollError(str(exc))
        one_off = tds.adjustments.get(month, ZERO)
        if adjustment_earnings > 0:   # the real lines replace any projection entered for this month
            if one_off > 0:
                result.warnings.append(f'The taxable adjustment of {one_off} entered for this month was replaced '
                                       'by the payroll adjustment lines entered for it.')
            one_off = ZERO
        month_income = earned_taxable + one_off + adjustment_taxable
        pf_now = sum((l.amount for l in result.lines if l.code == 'PF'), ZERO)
        pt_now = sum((l.amount for l in result.lines if l.code == 'PT'), ZERO)
        outcome = tax_calc.compute_tds(tds, month, month_income, [t for _, t in future],
                                       [m for m, _ in future], pf_now, pt_now)
        result.warnings.extend(outcome.warnings)
        if one_off > 0:
            result.warnings.append(f'One-off taxable items of {one_off} are included in TDS but are not '
                                   'an earning on this payslip yet (enter it as a payroll adjustment to pay it).')
        available = max(ZERO, result.gross_earnings - result.total_deductions)
        tds_amount = min(outcome.tds, available)
        if tds_amount < outcome.tds:
            result.warnings.append(f'TDS of {outcome.tds} is limited to the pay available ({tds_amount}). '
                                   'The shortfall moves to later months.')
        add(Kind.DEDUCTION, 'TDS', 'Income tax (TDS)', tds_amount,
            f'TY {outcome.details["tax_year"]}, {tds.regime} regime')
        result.taxable_earnings = month_income
        result.tds_info = {'tax_year': tds.tax_year, 'regime': tds.regime, 'taxable_month': month_income,
                           'tds': tds_amount, 'annual_tax': outcome.annual_tax,
                           'taxable_income': outcome.taxable_income, 'details': outcome.details}

    result.rule_refs = {
        'pf_rule': pf_rule.id, 'esi_rule': esi_rule.id, 'labour_code_rule': labour_rule.id,
        'salary_revision': salary.id, 'rules_as_of': str(month_end),
    }
    if tds is not None:
        result.rule_refs.update(tds.rule_refs)
    if auto_overtime:
        result.rule_refs['overtime_multiplier'] = str(overtime_multiplier)
    if lwf_applied is not None:
        result.rule_refs['lwf_rule'] = lwf_applied
    return result