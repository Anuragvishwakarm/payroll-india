"""
Settlement statement PDF. No Django: it takes StatementData and returns PDF bytes.
Reuses the payslip PDF's fonts and helpers so both documents look alike.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from apps.payroll.pdf import _cell, _new_pdf, inr, rupees_in_words

from .labels import LABELS, LINE_HI


@dataclass
class StatementData:
    company_name: str
    company_lines: list
    reference: str
    employee_code: str
    name: str
    designation: str
    department: str
    pan: str
    bank: str
    date_of_joining: date
    exit_date: date
    exit_reason: str
    service: str
    earnings: list = field(default_factory=list)     # (code, name, amount)
    deductions: list = field(default_factory=list)
    gross: Decimal = Decimal('0')
    total_deductions: Decimal = Decimal('0')
    net_payable: Decimal = Decimal('0')


def _row(pdf, key, value):
    en, hi = LABELS[key]
    _cell(pdf, 45, 5.5, en, size=8.5)
    _cell(pdf, 40, 5.5, hi, 'Deva', size=8)
    _cell(pdf, 95, 5.5, value, style='B', size=9, nl=True)


def _table(pdf, key, rows, total_key, total):
    en, hi = LABELS[key]
    pdf.set_fill_color(230, 236, 245)
    _cell(pdf, 80, 7, en, style='B', size=9.5, fill=True)
    _cell(pdf, 65, 7, hi, 'Deva', 'B', 9, fill=True)
    _cell(pdf, 35, 7, LABELS['amount'][0], style='B', size=8.5, align='R', fill=True, nl=True)
    for code, name, amount in rows:
        _cell(pdf, 80, 6, name)
        _cell(pdf, 65, 6, LINE_HI.get(code, ''), 'Deva', size=8.5)
        _cell(pdf, 35, 6, inr(amount), align='R', nl=True)
    pdf.set_draw_color(120, 120, 120)
    pdf.line(15, pdf.get_y() + 0.5, 195, pdf.get_y() + 0.5)
    pdf.ln(1)
    t_en, t_hi = LABELS[total_key]
    _cell(pdf, 80, 6.5, t_en, style='B')
    _cell(pdf, 65, 6.5, t_hi, 'Deva', 'B', 8.5)
    _cell(pdf, 35, 6.5, inr(total), style='B', align='R', nl=True)
    pdf.ln(3)


def render_statement(data, fonts_dir):
    pdf = _new_pdf(fonts_dir)
    pdf.set_title(f'Full and final settlement {data.employee_code}')
    pdf.set_author(data.company_name)
    pdf.add_page()
    _cell(pdf, 0, 7, data.company_name, style='B', size=14, align='C', nl=True)
    for line in data.company_lines:
        _cell(pdf, 0, 4, line, size=8, align='C', nl=True)
    pdf.ln(2)
    en, hi = LABELS['title']
    _cell(pdf, 115, 8, en, style='B', size=12)
    _cell(pdf, 65, 8, hi, 'Deva', 'B', 12, align='R', nl=True)
    pdf.set_draw_color(120, 120, 120)
    pdf.line(15, pdf.get_y(), 195, pdf.get_y())
    pdf.ln(2)

    for key, value in (('code', data.employee_code), ('name', data.name),
                       ('designation', data.designation or '-'), ('department', data.department or '-'),
                       ('pan', data.pan or '-'), ('bank', data.bank or '-'),
                       ('joining', f'{data.date_of_joining:%d %b %Y}'),
                       ('exit_date', f'{data.exit_date:%d %b %Y}'), ('reason', data.exit_reason),
                       ('service', data.service)):
        _row(pdf, key, value)
    pdf.ln(3)

    _table(pdf, 'earnings', data.earnings, 'gross', data.gross)
    _table(pdf, 'deductions', data.deductions, 'total_deductions', data.total_deductions)

    key = 'net_payable' if data.net_payable >= 0 else 'recoverable'
    n_en, n_hi = LABELS[key]
    pdf.set_fill_color(214, 234, 220)
    _cell(pdf, 80, 9, n_en, style='B', size=11, fill=True)
    _cell(pdf, 65, 9, n_hi, 'Deva', 'B', 10, fill=True)
    _cell(pdf, 35, 9, inr(abs(data.net_payable)), style='B', size=11, align='R', fill=True, nl=True)
    _cell(pdf, 0, 6, rupees_in_words(abs(data.net_payable)), size=8.5, nl=True)
    pdf.ln(3)
    note_en, note_hi = LABELS['note']
    _cell(pdf, 0, 4, note_en, size=7.5, nl=True)
    _cell(pdf, 0, 4, note_hi, 'Deva', size=7.5, nl=True)

    pdf.set_y(-30)
    f_en, f_hi = LABELS['footer']
    _cell(pdf, 0, 4, f_en, size=7.5, align='C', nl=True)
    _cell(pdf, 0, 4, f_hi, 'Deva', size=7.5, align='C', nl=True)
    _cell(pdf, 0, 4, f'Ref: {data.reference}', size=7, align='C', nl=True)
    return bytes(pdf.output())