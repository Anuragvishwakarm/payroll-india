"""
Statements for loans, bonus runs and arrears: one PDF and one Excel file for each.
The builders read saved records and return a Statement; render_pdf / render_xlsx turn it into bytes.
"""
from dataclasses import dataclass, field
from decimal import Decimal
import io

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import exports, pdf
from .files import ExportError, safe_text
from .models import ArrearsStatement, BonusRun, Loan, LoanInstallment
from .pdf import FontsMissing, inr  # noqa: F401  (re-exported for the views)

ZERO = Decimal('0')
KINDS = {
    'pdf': ('application/pdf', '.pdf'),
    'xlsx': ('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', '.xlsx'),
}


@dataclass
class Statement:
    title: str
    stem: str                 # file name without extension
    reference: str
    company_name: str
    company_lines: list
    info: list                # [(label, value)]
    headers: list
    widths: list              # millimetres, adding up to 180
    aligns: list              # 'L' or 'R' for each column
    money: set                # column numbers shown as money
    rows: list
    total: list = None
    summary: list = field(default_factory=list)
    x_headers: list = None    # the Excel file may carry more columns than the PDF
    x_money: set = None
    x_rows: list = None
    x_total: list = None


def _day(value):
    return timezone.localtime(value).strftime('%d %b %Y') if value else ''


def _text(value, money):
    if isinstance(value, Decimal):
        return inr(value) if money else f'{value.normalize():f}'
    return '' if value is None else str(value)


def _fit(doc, text, width, style='', size=8.5):
    """Shorten text so it stays inside its cell."""
    doc.set_font('Latin', style, size)
    if doc.get_string_width(text) <= width - 2:
        return text
    while text and doc.get_string_width(text + '..') > width - 2:
        text = text[:-1]
    return text.rstrip() + '..'


def _company(company):
    return company.legal_name or company.name, exports._company_lines(company)


# ---------------------------------------------------------------- builders
def loan_statement(loan):
    from . import loans   # imported here: keeps start-up imports light
    if loan.status not in (Loan.Status.APPROVED, Loan.Status.CLOSED):
        raise ExportError('A statement can only be made for an approved or closed loan.')
    emp = loan.employee
    schedule = list(loan.schedule.all())
    Status = LoanInstallment.Status

    def total_of(status):
        return sum((i.amount for i in schedule if i.status == status), ZERO)

    emi = loans.split_emis(loan.principal, loan.installments)[0]
    info = [('Employee code', emp.employee_code), ('Employee', emp.full_name),
            ('Type', loan.get_kind_display()), ('Status', loan.get_status_display()),
            ('Amount (INR)', inr(loan.principal)), ('EMIs', f'{loan.installments} x {inr(emi)}'),
            ('First EMI month', f'{loan.start_month:%b %Y}')]
    if loan.approved_at:
        info.append(('Approved on', _day(loan.approved_at)))
    if loan.closed_at:
        info.append(('Closed on', _day(loan.closed_at)))
    if loan.close_note:
        info.append(('Closing note', loan.close_note))
    if loan.purpose:
        info.append(('Purpose', loan.purpose))

    rows = [[n, f'{i.month:%b %Y}', i.amount, i.get_status_display(), i.skip_reason]
            for n, i in enumerate(schedule, start=1)]
    summary = [('Recovered through payroll', inr(total_of(Status.DEDUCTED)))]
    settled = total_of(Status.SETTLED)
    if settled:
        summary.append(('Settled at final settlement', inr(settled)))
    summary.append(('Outstanding', inr(total_of(Status.SCHEDULED))))

    name, lines = _company(loan.company)
    return Statement(
        title=f'{loan.get_kind_display()} statement', reference=f'LN-{loan.id}',
        stem=f'loan_statement_{exports._clean(emp.employee_code)}_{loan.start_month:%Y-%m}_{loan.id}',
        company_name=name, company_lines=lines, info=info,
        headers=['No.', 'EMI month', 'EMI', 'Status', 'Note'], widths=[14, 40, 40, 36, 50],
        aligns=['L', 'L', 'R', 'L', 'L'], money={2}, rows=rows, summary=summary)


def bonus_statement(run):
    from . import bonus
    if run.status == BonusRun.Status.DRAFT:
        raise ExportError('Calculate the bonus run first: a draft has no lines.')
    lines = list(run.lines.select_related('employee'))
    if not lines:
        raise ExportError('This bonus run has no lines.')

    rows, x_rows = [], []
    for l in lines:
        payable = l.amount if l.included else ZERO
        note = l.reason or ('' if l.included else 'Excluded')
        emp = l.employee
        rows.append([emp.employee_code, emp.full_name, l.months_counted, l.paid_days, l.wage_base,
                     l.calculated_amount, payable, note])
        x_rows.append([emp.employee_code, emp.full_name, l.months_counted, l.paid_days, l.wage_base,
                       l.calculated_amount, payable, 'Yes' if l.included else 'No', l.reason])
    total = sum((l.amount for l in lines if l.included), ZERO)
    paid = sum(1 for l in lines if l.included and l.amount > 0)

    info = [('Financial year', bonus.fy_label(run.fy_start)), ('Paid in', f'{run.pay_month:%b %Y}'),
            ('Status', run.get_status_display()), ('Bonus rate', f'{run.rate.normalize():f}%'),
            ('Wage ceiling (INR/mo)', inr(run.wage_ceiling)), ('Eligibility (INR/mo)', inr(run.eligibility_limit)),
            ('Minimum days', str(run.min_days))]
    if run.posted_at:
        info.append(('Posted on', _day(run.posted_at)))
    name, company_lines = _company(run.company)
    return Statement(
        title='Statutory bonus statement', reference=f'BN-{run.id}',
        stem=f'bonus_statement_{exports._clean(bonus.fy_label(run.fy_start))}_{run.id}',
        company_name=name, company_lines=company_lines, info=info,
        headers=['Code', 'Name', 'Months', 'Paid days', 'Wage base', 'Calculated', 'Payable', 'Note'],
        widths=[18, 40, 12, 14, 24, 24, 24, 24], aligns=['L', 'L', 'R', 'R', 'R', 'R', 'R', 'L'],
        money={4, 5, 6}, rows=rows, total=['Total', '', '', '', '', '', total, ''],
        summary=[('Employees paid', str(paid)), ('Employees not paid', str(len(lines) - paid)),
                 ('Total bonus payable', inr(total))],
        x_headers=['Employee code', 'Name', 'Months counted', 'Paid days', 'Wage base', 'Calculated bonus',
                   'Bonus payable', 'Included', 'Reason'],
        x_money={4, 5, 6}, x_rows=x_rows, x_total=['Total', '', '', '', '', '', total, '', ''])


def arrears_statement(statement):
    if statement.status == ArrearsStatement.Status.DRAFT:
        raise ExportError('Calculate the arrears statement first: a draft has no lines.')
    lines = list(statement.lines.all())
    if not lines:
        raise ExportError('This arrears statement has no lines.')
    emp = statement.employee

    rows, x_rows = [], []
    for l in lines:
        payable = l.amount if l.included else ZERO
        note = l.reason or ('' if l.included else 'Excluded')
        rows.append([f'{l.month:%b %Y}', l.old_monthly, l.new_monthly, l.month_days, l.paid_days,
                     l.calculated_amount, payable, note])
        x_rows.append([f'{l.month:%b %Y}', l.old_monthly, l.new_monthly, l.month_days, l.paid_days,
                       l.calculated_amount, payable, 'Yes' if l.included else 'No', l.reason])
    total = sum((l.amount for l in lines if l.included), ZERO)

    info = [('Employee code', emp.employee_code), ('Employee', emp.full_name),
            ('Revision from', f'{statement.revision.effective_from:%d %b %Y}'),
            ('Paid in', f'{statement.pay_month:%b %Y}'), ('Status', statement.get_status_display())]
    if statement.posted_at:
        info.append(('Posted on', _day(statement.posted_at)))
    name, company_lines = _company(statement.company)
    return Statement(
        title='Arrears statement', reference=f'AR-{statement.id}',
        stem=f'arrears_statement_{exports._clean(emp.employee_code)}_{statement.revision.effective_from:%Y-%m-%d}_{statement.id}',
        company_name=name, company_lines=company_lines, info=info,
        headers=['Month', 'Old monthly', 'New monthly', 'Days', 'Paid days', 'Calculated', 'Payable', 'Note'],
        widths=[22, 26, 26, 16, 16, 26, 26, 22], aligns=['L', 'R', 'R', 'R', 'R', 'R', 'R', 'L'],
        money={1, 2, 5, 6}, rows=rows, total=['Total', '', '', '', '', '', total, ''],
        summary=[('Total arrears payable', inr(total))],
        x_headers=['Month', 'Old monthly', 'New monthly', 'Month days', 'Paid days', 'Calculated arrears',
                   'Arrears payable', 'Included', 'Reason'],
        x_money={1, 2, 5, 6}, x_rows=x_rows, x_total=['Total', '', '', '', '', '', total, '', ''])


# ---------------------------------------------------------------- renderers
def render_pdf(st):
    doc = pdf._new_pdf(exports.fonts_dir())
    doc.set_title(f'{st.title} {st.reference}')
    doc.set_author(st.company_name)
    doc.add_page()
    cell = pdf._cell

    cell(doc, 0, 7, st.company_name, style='B', size=14, align='C', nl=True)
    for line in st.company_lines:
        cell(doc, 0, 4, line, size=8, align='C', nl=True)
    doc.ln(2)
    cell(doc, 0, 8, st.title, style='B', size=12, nl=True)
    doc.set_draw_color(120, 120, 120)
    doc.line(15, doc.get_y(), 195, doc.get_y())
    doc.ln(2)

    for i in range(0, len(st.info), 2):
        y = doc.get_y()
        for j, (label, value) in enumerate(st.info[i:i + 2]):
            doc.set_xy(15 + j * 90, y)
            cell(doc, 32, 5, _fit(doc, label, 32, size=8), size=8)
            cell(doc, 56, 5, _fit(doc, value, 56, 'B', 8.5), style='B', size=8.5)
        doc.set_y(y + 5.5)
    doc.ln(1)
    cell(doc, 0, 4, 'All amounts are in Indian rupees (INR).', size=7.5, nl=True)
    doc.ln(2)

    last = len(st.headers) - 1

    def header():
        doc.set_fill_color(230, 236, 245)
        for k, text in enumerate(st.headers):
            cell(doc, st.widths[k], 7, text, style='B', size=8.5, align=st.aligns[k], fill=True, nl=(k == last))

    header()
    for row in st.rows:
        if doc.get_y() > 268:
            doc.add_page()
            header()
        for k, value in enumerate(row):
            text = _fit(doc, _text(value, k in st.money), st.widths[k])
            cell(doc, st.widths[k], 6, text, size=8.5, align=st.aligns[k], nl=(k == last))

    if st.total:
        if doc.get_y() > 268:
            doc.add_page()
        doc.set_draw_color(120, 120, 120)
        doc.line(15, doc.get_y() + 0.5, 195, doc.get_y() + 0.5)
        doc.ln(1)
        for k, value in enumerate(st.total):
            text = _fit(doc, _text(value, k in st.money), st.widths[k], 'B')
            cell(doc, st.widths[k], 6.5, text, style='B', size=8.5, align=st.aligns[k], nl=(k == last))

    if st.summary:
        doc.ln(3)
        for label, value in st.summary:
            if doc.get_y() > 270:
                doc.add_page()
            cell(doc, 70, 6, label, style='B', size=9)
            cell(doc, 40, 6, value, size=9, align='R', nl=True)
    doc.ln(4)
    cell(doc, 0, 4, f'Ref: {st.reference}   Generated on {timezone.localdate():%d %b %Y}', size=7.5, align='C', nl=True)
    return bytes(doc.output())


def _value(value):
    return safe_text(value) if isinstance(value, str) else value


def render_xlsx(st):
    headers = st.x_headers or st.headers
    money = st.x_money if st.x_money is not None else st.money
    rows = st.x_rows if st.x_rows is not None else st.rows
    total = st.x_total if st.x_total is not None else st.total

    wb = Workbook()
    ws = wb.active
    ws.title = st.title[:31]
    ws['A1'] = safe_text(f'{st.company_name} - {st.title}')
    ws['A1'].font = Font(bold=True, size=13)
    for label, value in st.info:
        ws.append([safe_text(label), safe_text(value)])
        ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    ws.append(['All amounts are in Indian rupees (INR).'])
    ws.append([])
    ws.append(headers)
    header_row = ws.max_row
    fill = PatternFill('solid', fgColor='DCE6F1')
    for c in ws[header_row]:
        c.font, c.fill = Font(bold=True), fill
        c.alignment = Alignment(wrap_text=True, vertical='center', horizontal='center')

    for row in rows:
        ws.append([_value(v) for v in row])
    if total:
        ws.append([_value(v) for v in total])
        for c in ws[ws.max_row]:
            c.font = Font(bold=True)
    for r in ws.iter_rows(min_row=header_row + 1, max_row=ws.max_row):
        for k in money:
            r[k].number_format = '#,##0.00'

    if st.summary:
        ws.append([])
        for label, value in st.summary:
            ws.append([safe_text(label), safe_text(value)])
            ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    for i, text in enumerate(headers, start=1):
        ws.column_dimensions[get_column_letter(i)].width = 30 if text in ('Name', 'Note', 'Reason') else 18
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- files for the views
def _build(st, kind):
    if kind not in KINDS:
        raise ExportError('Use file=pdf or file=xlsx.')
    content = render_pdf(st) if kind == 'pdf' else render_xlsx(st)
    return content, f'{st.stem}{KINDS[kind][1]}', len(st.rows)


def loan_file(loan, kind):
    """(bytes, file name, rows)"""
    return _build(loan_statement(loan), kind)


def bonus_file(run, kind):
    return _build(bonus_statement(run), kind)


def arrears_file(statement, kind):
    return _build(arrears_statement(statement), kind)


def file_response(content, name):
    response = HttpResponse(content, content_type=KINDS['pdf' if name.endswith('.pdf') else 'xlsx'][0])
    response['Content-Disposition'] = f'attachment; filename="{name}"'
    return response
