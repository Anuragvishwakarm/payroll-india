"""Turns saved payslips into compliance report files. Only approved or locked runs are ever used."""
import re
from datetime import date, timedelta
from decimal import Decimal

from apps.compliance.models import PFRule
from apps.payroll.engine import ADJUSTMENT_KINDS
from apps.payroll.exports import FINAL, require_final
from apps.payroll.models import PayrollRun, Payslip, PayslipLine

from . import files
from .files import ExportError  # noqa: F401  (re-exported for the views)

Kind = PayslipLine.Kind
ZERO = Decimal('0')
QUARTER_MONTHS = {1: (4, 5, 6), 2: (7, 8, 9), 3: (10, 11, 12), 4: (1, 2, 3)}
QUARTER_NAMES = {1: 'Apr-Jun', 2: 'Jul-Sep', 3: 'Oct-Dec', 4: 'Jan-Mar'}
PF_BASE = re.compile(r'% of (\d+(?:\.\d+)?)$')   # the engine writes the PF wage base into the PF line note
XLSX_NOTE = 'Approved figures only'
ONE_OFF_CODES = {code for line_kind, code, _name, _taxable in ADJUSTMENT_KINDS.values() if line_kind == Kind.EARNING}


def _one_off(payslip):
    """Bonus, arrears, overtime and other one-off earnings paid on this payslip."""
    return sum((l.amount for l in payslip.lines.all() if l.kind == Kind.EARNING and l.code in ONE_OFF_CODES), ZERO)


def _regular_gross(payslip):
    """Gross without one-off earnings. PF, ESI and PT are calculated on this, so those reports use it."""
    return payslip.gross_earnings - _one_off(payslip)


def _slips(run):
    return (run.payslips.select_related('employee__branch')
            .prefetch_related('lines').order_by('employee__employee_code'))


def _line(payslip, kind, code):
    for line in payslip.lines.all():
        if line.kind == kind and line.code == code:
            return line
    return None


def _amount(payslip, kind, code):
    line = _line(payslip, kind, code)
    return line.amount if line else ZERO


def _who(employee):
    return f'{employee.employee_code} {employee.full_name}'


def _company_name(company):
    return company.legal_name or company.name


def _subtitle(run):
    return f'{run.month:%B %Y} - {run.get_status_display()}'


def pf_ecr(run):
    """(bytes, file name, count). One ECR line per employee with a PF deduction."""
    require_final(run)
    ceilings, rows, problems = {}, [], []
    for p in _slips(run):
        pf = _line(p, Kind.DEDUCTION, 'PF')
        if pf is None:
            continue
        emp = p.employee
        rule_id = p.rule_refs.get('pf_rule')
        if rule_id not in ceilings:
            rule = PFRule.objects.filter(pk=rule_id).first() if rule_id else None
            ceilings[rule_id] = rule.wage_ceiling if rule else None
        found = PF_BASE.search(pf.note or '')
        if not found or ceilings[rule_id] is None:
            problems.append(f'{_who(emp)}: the PF wage base cannot be read from the saved payslip.')
            continue
        base = Decimal(found.group(1))
        capped = min(base, ceilings[rule_id])        # EPS and EDLI wages are always capped
        rows.append(files.EcrRow(
            emp.employee_code, emp.full_name, emp.uan, p.gross_earnings, base, capped, capped,
            pf.amount, _amount(p, Kind.EMPLOYER, 'EPS_ER'), _amount(p, Kind.EMPLOYER, 'EPF_ER'),
            p.month_days - p.paid_days))
    problems += files.ecr_problems(rows)
    if problems:
        raise ExportError(problems)
    if not rows:
        raise ExportError('No employee has a provident fund deduction in this run.')
    return files.ecr_text(rows), f'pf_ecr_{run.month:%Y-%m}.txt', len(rows)


def esi_return(run):
    require_final(run)
    rows = []
    for p in _slips(run):
        ee = _line(p, Kind.DEDUCTION, 'ESI')
        if ee is None:
            continue
        emp = p.employee
        left = emp.date_of_exit
        last = left if left and (left.year, left.month) == (run.month.year, run.month.month) else None
        rows.append(files.EsiRow(emp.employee_code, emp.full_name, emp.esi_number, p.paid_days,
                                 _regular_gross(p), ee.amount, _amount(p, Kind.EMPLOYER, 'ESI_ER'), last))
    if not rows:
        raise ExportError('No employee has an ESI deduction in this run.')
    content = files.esi_xlsx(f'{_company_name(run.company)} - ESI return data', _subtitle(run), rows)
    return content, f'esi_return_{run.month:%Y-%m}.xlsx', len(rows)


def pt_challan(run):
    require_final(run)
    rows = []
    for p in _slips(run):
        pt = _line(p, Kind.DEDUCTION, 'PT')
        if pt is None:
            continue
        emp = p.employee
        rows.append(files.PtRow(emp.employee_code, emp.full_name, emp.get_gender_display(), emp.branch.name,
                                emp.work_state, emp.branch.pt_registration_number, _regular_gross(p), pt.amount))
    if not rows:
        raise ExportError('No Professional Tax was deducted in this run.')
    content = files.pt_xlsx(f'{_company_name(run.company)} - Professional tax challan data', _subtitle(run), rows)
    return content, f'pt_challan_{run.month:%Y-%m}.xlsx', len(rows)


def quarter_months(tax_year, quarter):
    """First days of the three months of a quarter. Tax year 2026 = April 2026 to March 2027."""
    return [date(tax_year + (1 if m < 4 else 0), m, 1) for m in QUARTER_MONTHS[quarter]]


def tds_return(company, tax_year, quarter):
    months = quarter_months(tax_year, quarter)
    runs = list(PayrollRun.objects.filter(company=company, month__in=months, status__in=FINAL))
    if not runs:
        raise ExportError(f'No approved or locked payroll run exists for tax year {tax_year}, quarter {quarter}.')
    included = sorted(r.month for r in runs)
    missing = [m for m in months if m not in included]
    slips = (Payslip.objects.filter(run__in=runs)
             .select_related('employee', 'run', 'tds_computation').prefetch_related('lines')
             .order_by('employee__employee_code', 'run__month'))
    rows, problems = [], []
    for p in slips:
        emp = p.employee
        computation = getattr(p, 'tds_computation', None)
        if computation is None:
            problems.append(f'{_who(emp)} ({p.run.month:%b %Y}): no TDS computation is saved for this payslip.')
            continue
        rows.append(files.TdsRow(emp.employee_code, emp.full_name, emp.pan, computation.regime, p.run.month,
                                 computation.taxable_income_month, _amount(p, Kind.DEDUCTION, 'TDS')))
    if problems:
        raise ExportError(problems)
    if not rows:
        raise ExportError('The payroll runs in this quarter have no payslips.')
    label = f'{tax_year}-{(tax_year + 1) % 100:02d}'
    content = files.tds_xlsx(
        f'{_company_name(company)} - TDS on salary, return data (Form 130/138)',
        f'Tax year {label}, Q{quarter} ({QUARTER_NAMES[quarter]})', rows, included, missing)
    return content, f'tds_return_{label}_Q{quarter}.xlsx', len({r.employee_code for r in rows})


def variance(run):
    """This run against the approved or locked run of the month before."""
    require_final(run)
    previous_month = (run.month - timedelta(days=1)).replace(day=1)
    previous = PayrollRun.objects.filter(company=run.company, month=previous_month, status__in=FINAL).first()
    if previous is None:
        raise ExportError(f'No approved or locked payroll run found for {previous_month:%B %Y} to compare with.')
    now = {p.employee_id: p for p in _slips(run)}
    before = {p.employee_id: p for p in _slips(previous)}
    rows = []
    for employee_id in now.keys() | before.keys():
        cur, old = now.get(employee_id), before.get(employee_id)
        emp = (cur or old).employee
        rows.append(files.VarianceRow(
            emp.employee_code, emp.full_name,
            old.gross_earnings if old else None, cur.gross_earnings if cur else None,
            old.net_pay if old else None, cur.net_pay if cur else None,
            _one_off(old) if old else None, _one_off(cur) if cur else None))
    if not rows:
        raise ExportError('Both payroll runs have no payslips.')
    rows.sort(key=lambda r: r.employee_code)
    content = files.variance_xlsx(
        f'{_company_name(run.company)} - Month-on-month variance',
        f'{run.month:%B %Y} compared with {previous_month:%B %Y}', rows)
    return content, f'variance_{previous_month:%Y-%m}_to_{run.month:%Y-%m}.xlsx', len(rows)


def lwf_statement(run):
    """State-wise Labour Welfare Fund statement of one approved or locked run."""
    require_final(run)
    rows = []
    for p in _slips(run):
        employee_line = _line(p, Kind.DEDUCTION, 'LWF')
        employer_line = _line(p, Kind.EMPLOYER, 'LWF_ER')
        if employee_line is None and employer_line is None:
            continue
        emp = p.employee
        state = (employee_line or employer_line).note or emp.work_state   # the state used when the payslip was made
        rows.append(files.LwfRow(emp.employee_code, emp.full_name, state, _regular_gross(p),
                                 employee_line.amount if employee_line else ZERO,
                                 employer_line.amount if employer_line else ZERO))
    if not rows:
        raise ExportError('No Labour Welfare Fund was deducted in this run.')
    content = files.lwf_xlsx(f'{_company_name(run.company)} - Labour Welfare Fund statement', _subtitle(run), rows)
    return content, f'lwf_statement_{run.month:%Y-%m}.xlsx', len(rows)
