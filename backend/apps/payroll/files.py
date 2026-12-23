"""
Bank file, salary register and ZIP builders. No Django: plain values in, bytes out.
"""
import csv
import io
import re
import zipfile
from dataclasses import dataclass, field
from decimal import Decimal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ZERO = Decimal('0')
IFSC = re.compile(r'^[A-Z]{4}0[A-Z0-9]{6}$')
ACCOUNT = re.compile(r'^\d{9,18}$')


class ExportError(Exception):
    def __init__(self, problems):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__('; '.join(self.problems))


def safe_text(value):
    """Stop spreadsheet programs from running text such as =CMD() as a formula."""
    value = str(value or '')
    return "'" + value if value[:1] in ('=', '+', '-', '@', '\t', '\r') else value


@dataclass
class BankEntry:
    employee_code: str
    name: str
    account_number: str
    ifsc: str
    bank_name: str
    amount: Decimal


def bank_problems(entries):
    problems = []
    for e in entries:
        who = f'{e.employee_code} {e.name}'
        if not e.bank_name:
            problems.append(f'{who}: bank name is missing.')
        if not ACCOUNT.match(e.account_number or ''):
            problems.append(f'{who}: account number is missing or not 9 to 18 digits.')
        if not IFSC.match(e.ifsc or ''):
            problems.append(f'{who}: IFSC is missing or invalid.')
    return problems


def bank_csv(entries, narration):
    """Generic NEFT bulk-upload CSV. Refuses to build if anyone's bank details are incomplete."""
    problems = bank_problems(entries)
    if problems:
        raise ExportError(problems)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\r\n')
    writer.writerow(['Beneficiary name', 'Account number', 'IFSC', 'Bank name', 'Amount', 'Narration',
                     'Employee code'])
    for e in entries:
        writer.writerow([safe_text(e.name), e.account_number, e.ifsc, safe_text(e.bank_name),
                         f'{e.amount:.2f}', narration, safe_text(e.employee_code)])
    return out.getvalue().encode('utf-8')


@dataclass
class RegisterRow:
    employee_code: str
    name: str
    designation: str
    department: str
    paid_days: Decimal
    lop_days: Decimal
    lines: list = field(default_factory=list)   # (kind, code, name, amount)
    gross: Decimal = ZERO
    total_deductions: Decimal = ZERO
    net_pay: Decimal = ZERO
    employer_total: Decimal = ZERO


def register_xlsx(title, subtitle, rows):
    """One row per employee: a column for every earning, deduction and employer line, plus totals."""
    columns = {'earning': {}, 'deduction': {}, 'employer': {}}   # kind -> {code: name}, in order seen
    for row in rows:
        for kind, code, name, _ in row.lines:
            columns[kind].setdefault(code, name)

    headers = ['Employee code', 'Name', 'Designation', 'Department', 'Paid days', 'LOP days']
    headers += list(columns['earning'].values()) + ['Gross earnings']
    headers += list(columns['deduction'].values()) + ['Total deductions', 'Net pay']
    headers += list(columns['employer'].values()) + ['Employer total']

    wb = Workbook()
    ws = wb.active
    ws.title = 'Salary register'
    ws['A1'] = safe_text(title)
    ws['A1'].font = Font(bold=True, size=13)
    ws['A2'] = safe_text(subtitle)
    ws.append([])
    ws.append(headers)
    header_row = ws.max_row
    fill = PatternFill('solid', fgColor='DCE6F1')
    for cell in ws[header_row]:
        cell.font, cell.fill = Font(bold=True), fill
        cell.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')

    totals = {}

    def money_values(row):
        amounts = {(kind, code): ZERO for kind in columns for code in columns[kind]}
        for kind, code, _, amount in row.lines:
            amounts[(kind, code)] += amount
        values = [amounts[('earning', c)] for c in columns['earning']] + [row.gross]
        values += [amounts[('deduction', c)] for c in columns['deduction']]
        values += [row.total_deductions, row.net_pay]
        values += [amounts[('employer', c)] for c in columns['employer']] + [row.employer_total]
        return values

    for row in rows:
        values = money_values(row)
        for i, v in enumerate(values):
            totals[i] = totals.get(i, ZERO) + v
        ws.append([safe_text(row.employee_code), safe_text(row.name), safe_text(row.designation),
                   safe_text(row.department), row.paid_days, row.lop_days] + values)

    ws.append(['Total', '', '', '', '', ''] + [totals.get(i, ZERO) for i in range(len(headers) - 6)])
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True)
    for r in ws.iter_rows(min_row=header_row + 1, min_col=5):
        for cell in r:
            cell.number_format = '#,##0.00'
    for i in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 14 if i > 4 else 22
    ws.freeze_panes = ws.cell(row=header_row + 1, column=3)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def zip_files(items):
    """items = [(file name, bytes)]"""
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in items:
            archive.writestr(name, content)
    return out.getvalue()