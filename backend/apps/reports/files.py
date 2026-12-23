"""
Compliance report builders. No Django: plain values in, bytes out.
"""
import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.payroll.files import ExportError, safe_text

ZERO = Decimal('0')
UAN = re.compile(r'^\d{12}$')
ESI_IP = re.compile(r'^\d{10}$')
PAN = re.compile(r'^[A-Z]{5}[0-9]{4}[A-Z]$')
MONEY_FORMAT = '#,##0.00'


def whole(value):
    """Nearest whole number, halves rounded up, as an int."""
    return int(Decimal(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def percent(change, base):
    """Change as a percentage of base, 2 decimals. None when base is zero."""
    if not base:
        return None
    return (Decimal(change) * 100 / Decimal(base)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def _total(values):
    return sum(values, ZERO)


def _months(months):
    return ', '.join(f'{m:%b %Y}' for m in months)


def _table(ws, title, subtitle, headers, rows, money=(), total=None):
    """Title, subtitle, blank row, bold header, data rows and an optional bold total row."""
    ws.append([safe_text(title)])
    ws.append([safe_text(subtitle)])
    ws.append([])
    ws.append(headers)
    header_row = ws.max_row
    ws['A1'].font = Font(bold=True, size=13)
    fill = PatternFill('solid', fgColor='DCE6F1')
    for cell in ws[header_row]:
        cell.font, cell.fill = Font(bold=True), fill
        cell.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')
    for row in rows:
        ws.append(row)
    if total is not None:
        ws.append(total)
        for cell in ws[ws.max_row]:
            cell.font = Font(bold=True)
    for r in ws.iter_rows(min_row=header_row + 1):
        for cell in r:
            if cell.column in money:
                cell.number_format = MONEY_FORMAT
    for i in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 24 if i <= 3 else 16
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)


def _save(wb):
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- PF ECR
@dataclass
class EcrRow:
    employee_code: str
    name: str
    uan: str
    gross_wages: Decimal
    epf_wages: Decimal
    eps_wages: Decimal
    edli_wages: Decimal
    epf_employee: Decimal     # EPF contribution remitted (employee share)
    eps_employer: Decimal     # EPS contribution remitted
    epf_employer: Decimal     # EPF-EPS difference remitted by the employer
    ncp_days: Decimal         # days not worked


def ecr_problems(rows):
    return [f'{r.employee_code} {r.name}: UAN is missing or not 12 digits.'
            for r in rows if not UAN.match(r.uan or '')]


def ecr_text(rows):
    """EPFO ECR text upload: 11 fields per member, separated by #~#, whole rupees."""
    problems = ecr_problems(rows)
    if problems:
        raise ExportError(problems)
    lines = []
    for r in rows:
        name = ' '.join(re.sub(r'[#~]', ' ', r.name).split())
        fields = [r.uan, name, whole(r.gross_wages), whole(r.epf_wages), whole(r.eps_wages),
                  whole(r.edli_wages), whole(r.epf_employee), whole(r.eps_employer),
                  whole(r.epf_employer), whole(r.ncp_days), 0]
        lines.append('#~#'.join(str(f) for f in fields))
    return ('\n'.join(lines) + '\n').encode('utf-8')


# ---------------------------------------------------------------- ESI
@dataclass
class EsiRow:
    employee_code: str
    name: str
    ip_number: str
    days: Decimal
    wages: Decimal
    employee_contribution: Decimal
    employer_contribution: Decimal
    last_working_day: date = None


def esi_problems(rows):
    return [f'{r.employee_code} {r.name}: ESI IP number is missing or not 10 digits.'
            for r in rows if not ESI_IP.match(r.ip_number or '')]


def esi_xlsx(title, subtitle, rows):
    """Sheet 'Upload' follows the ESIC monthly contribution template; 'Summary' adds the money."""
    problems = esi_problems(rows)
    if problems:
        raise ExportError(problems)
    wb = Workbook()
    upload = wb.active
    upload.title = 'Upload'
    upload.append(['IP Number', 'IP Name', 'No of days for which wages paid', 'Total monthly wages',
                   'Reason code for zero working days', 'Last working day'])
    for r in rows:
        last = r.last_working_day.strftime('%d/%m/%Y') if r.last_working_day else None
        upload.append([r.ip_number, safe_text(r.name), whole(r.days), whole(r.wages), None, last])
    for cell in upload[1]:
        cell.font = Font(bold=True)

    data = [[safe_text(r.employee_code), safe_text(r.name), r.ip_number, whole(r.days), r.wages,
             r.employee_contribution, r.employer_contribution,
             r.employee_contribution + r.employer_contribution] for r in rows]
    ee, er = _total(r.employee_contribution for r in rows), _total(r.employer_contribution for r in rows)
    _table(wb.create_sheet('Summary'), title, subtitle,
           ['Employee code', 'IP name', 'IP number', 'Days paid', 'Total monthly wages',
            'Employee contribution', 'Employer contribution', 'Total contribution'],
           data, money={5, 6, 7, 8},
           total=['Total', '', '', '', _total(r.wages for r in rows), ee, er, ee + er])
    return _save(wb)


# ---------------------------------------------------------------- Professional tax
@dataclass
class PtRow:
    employee_code: str
    name: str
    gender: str
    branch: str
    state: str
    registration: str
    gross: Decimal
    tax: Decimal


def pt_problems(rows):
    seen, out = set(), []
    for r in rows:
        if not r.registration and r.branch not in seen:
            seen.add(r.branch)
            out.append(f'Branch {r.branch} ({r.state}): PT registration number is missing.')
    return out


def pt_xlsx(title, subtitle, rows):
    problems = pt_problems(rows)
    if problems:
        raise ExportError(problems)
    groups = {}
    for r in rows:
        g = groups.setdefault((r.state, r.registration), [r.state, r.registration, 0, ZERO, ZERO])
        g[2] += 1
        g[3] += r.gross
        g[4] += r.tax
    wb = Workbook()
    wb.active.title = 'Challan'
    _table(wb.active, title, subtitle,
           ['State', 'PT registration number', 'Employees', 'Gross wages', 'Professional tax payable'],
           [groups[k] for k in sorted(groups)], money={4, 5},
           total=['Total', '', len(rows), _total(r.gross for r in rows), _total(r.tax for r in rows)])
    detail = [[safe_text(r.employee_code), safe_text(r.name), r.gender, safe_text(r.branch), r.state,
               r.gross, r.tax] for r in rows]
    _table(wb.create_sheet('Employee detail'), title, subtitle,
           ['Employee code', 'Name', 'Gender', 'Branch', 'State', 'Gross wages', 'Professional tax'],
           detail, money={6, 7}, total=['Total', '', '', '', '', _total(r.gross for r in rows),
                                        _total(r.tax for r in rows)])
    return _save(wb)


# ---------------------------------------------------------------- TDS return data
@dataclass
class TdsRow:
    employee_code: str
    name: str
    pan: str
    regime: str
    month: date
    taxable_income: Decimal
    tds: Decimal


def tds_problems(rows):
    seen, out = set(), []
    for r in rows:
        if r.employee_code not in seen and not PAN.match(r.pan or ''):
            seen.add(r.employee_code)
            out.append(f'{r.employee_code} {r.name}: PAN is missing or invalid.')
    return out


def tds_xlsx(title, subtitle, rows, months_included, months_missing):
    problems = tds_problems(rows)
    if problems:
        raise ExportError(problems)
    rows = sorted(rows, key=lambda r: (r.employee_code, r.month))
    note = (f'{subtitle}. Months with approved payroll: {_months(months_included)}. '
            f'Months missing: {_months(months_missing) or "none"}.')

    people = {}
    for r in rows:
        p = people.setdefault(r.employee_code,
                              [safe_text(r.employee_code), safe_text(r.name), r.pan, r.regime, ZERO, ZERO])
        p[3] = r.regime
        p[4] += r.taxable_income
        p[5] += r.tds
    total_income, total_tds = _total(r.taxable_income for r in rows), _total(r.tds for r in rows)

    wb = Workbook()
    wb.active.title = 'Quarter summary'
    _table(wb.active, title, note,
           ['Employee code', 'Name', 'PAN', 'Regime', 'Taxable salary', 'TDS deducted'],
           list(people.values()), money={5, 6}, total=['Total', '', '', '', total_income, total_tds])

    detail = [[safe_text(r.employee_code), safe_text(r.name), r.pan, f'{r.month:%b %Y}', r.regime,
               r.taxable_income, r.tds] for r in rows]
    _table(wb.create_sheet('Monthly detail'), title, note,
           ['Employee code', 'Name', 'PAN', 'Month', 'Regime', 'Taxable salary', 'TDS deducted'],
           detail, money={6, 7}, total=['Total', '', '', '', '', total_income, total_tds])

    deposits = []
    for m in months_included:
        in_month = [r for r in rows if r.month == m]
        deposits.append([f'{m:%b %Y}', sum(1 for r in in_month if r.tds > 0),
                         _total(r.tds for r in in_month), None, None, None])
    _table(wb.create_sheet('Monthly deposits'), title, note,
           ['Month', 'Employees deducted', 'TDS to deposit', 'Challan BSR code', 'Challan serial number',
            'Deposit date'], deposits, money={3}, total=['Total', '', total_tds, '', '', ''])
    return _save(wb)


# ---------------------------------------------------------------- Variance
@dataclass
class VarianceRow:
    employee_code: str
    name: str
    prev_gross: Decimal   # None = not paid last month
    gross: Decimal        # None = not paid this month
    prev_net: Decimal
    net: Decimal
    prev_one_off: Decimal = None   # one-off earnings last month
    one_off: Decimal = None        # one-off earnings this month


def variance_flag(r):
    if r.prev_gross is None:
        return 'New this month'
    if r.gross is None:
        return 'Not paid this month'
    if r.gross != r.prev_gross and r.gross - (r.one_off or ZERO) == r.prev_gross - (r.prev_one_off or ZERO):
        return 'One-off adjustments'
    if r.gross != r.prev_gross:
        return 'Gross changed'
    if r.net != r.prev_net:
        return 'Net changed'
    return ''


def variance_xlsx(title, subtitle, rows):
    data = []
    for r in rows:
        pg, g, pn, n = (v or ZERO for v in (r.prev_gross, r.gross, r.prev_net, r.net))
        data.append([safe_text(r.employee_code), safe_text(r.name), pg, g, g - pg, percent(g - pg, pg),
                     pn, n, n - pn, percent(n - pn, pn), variance_flag(r)])
    tpg, tg, tpn, tn = (_total(row[i] for row in data) for i in (2, 3, 6, 7))
    wb = Workbook()
    wb.active.title = 'Variance'
    _table(wb.active, title, subtitle,
           ['Employee code', 'Name', 'Previous gross', 'Gross', 'Gross change', 'Gross change %',
            'Previous net pay', 'Net pay', 'Net change', 'Net change %', 'Remark'],
           data, money={3, 4, 5, 7, 8, 9},
           total=['Total', '', tpg, tg, tg - tpg, percent(tg - tpg, tpg),
                  tpn, tn, tn - tpn, percent(tn - tpn, tpn), ''])
    return _save(wb)


@dataclass
class LwfRow:
    employee_code: str
    name: str
    state: str
    gross: Decimal
    employee_amount: Decimal
    employer_amount: Decimal


def lwf_xlsx(title, subtitle, rows):
    groups = {}
    for r in rows:
        g = groups.setdefault(r.state, [r.state, 0, ZERO, ZERO, ZERO])
        g[1] += 1
        g[2] += r.employee_amount
        g[3] += r.employer_amount
        g[4] += r.employee_amount + r.employer_amount
    ee, er = _total(r.employee_amount for r in rows), _total(r.employer_amount for r in rows)
    wb = Workbook()
    wb.active.title = 'State summary'
    _table(wb.active, title, subtitle,
           ['State', 'Employees', 'Employee contribution', 'Employer contribution', 'Total payable'],
           [groups[k] for k in sorted(groups)], money={3, 4, 5}, total=['Total', len(rows), ee, er, ee + er])
    detail = [[safe_text(r.employee_code), safe_text(r.name), r.state, r.gross, r.employee_amount,
               r.employer_amount] for r in rows]
    _table(wb.create_sheet('Employee detail'), title, subtitle,
           ['Employee code', 'Name', 'State', 'Gross wages', 'Employee contribution', 'Employer contribution'],
           detail, money={4, 5, 6}, total=['Total', '', '', _total(r.gross for r in rows), ee, er])
    return _save(wb)
