"""
Payslip PDF. No Django here: it takes a SlipData and returns PDF bytes, so it is easy to test.
Devanagari needs fpdf2 with uharfbuzz (text shaping) and a Devanagari font.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from .labels import LABELS, LINE_HI

# (script, style) -> font file inside the fonts folder
FONT_FILES = {
    ('Latin', ''): 'NotoSans-Regular.ttf',
    ('Latin', 'B'): 'NotoSans-Bold.ttf',
    ('Deva', ''): 'NotoSansDevanagari-Regular.ttf',
    ('Deva', 'B'): 'NotoSansDevanagari-Bold.ttf',
}


class FontsMissing(Exception):
    pass


@dataclass
class SlipData:
    company_name: str
    company_lines: list
    month: date
    reference: str
    employee_code: str
    name: str
    designation: str
    department: str
    pan: str
    uan: str
    bank: str                 # e.g. "HDFC Bank, ending 1234"
    date_of_joining: date
    paid_days: Decimal
    lop_days: Decimal
    earnings: list = field(default_factory=list)    # (code, name, amount)
    deductions: list = field(default_factory=list)
    employer: list = field(default_factory=list)
    gross: Decimal = Decimal('0')
    total_deductions: Decimal = Decimal('0')
    net_pay: Decimal = Decimal('0')


def inr(value):
    """1234567.5 -> 12,34,567.50"""
    sign, digits = ('-' if Decimal(value) < 0 else ''), f'{abs(Decimal(value)):.2f}'
    whole, frac = digits.split('.')
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return f'{sign}{",".join(groups + [tail]) if groups else tail}.{frac}'


_ONES = ('Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen '
         'Sixteen Seventeen Eighteen Nineteen').split()
_TENS = 'Zero Ten Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety'.split()


def _below_thousand(n):
    words = []
    if n >= 100:
        words.append(f'{_ONES[n // 100]} Hundred')
        n %= 100
    if n >= 20:
        words.append(_TENS[n // 10] + (f'-{_ONES[n % 10]}' if n % 10 else ''))
    elif n:
        words.append(_ONES[n])
    return ' '.join(words)


def rupees_in_words(amount):
    amount = Decimal(amount).quantize(Decimal('0.01'))
    rupees, paise = int(amount), int((amount - int(amount)) * 100)
    parts = []
    for size, name in ((10 ** 7, 'Crore'), (10 ** 5, 'Lakh'), (1000, 'Thousand')):
        count, rupees = divmod(rupees, size)
        if count:
            parts.append(f'{_below_thousand(count)} {name}')
    if rupees:
        parts.append(_below_thousand(rupees))
    text = ' '.join(parts) or 'Zero'
    if paise:
        text += f' and {_below_thousand(paise)} Paise'
    return f'Rupees {text} Only'


def _new_pdf(fonts_dir):
    folder = Path(fonts_dir)
    missing = [name for name in FONT_FILES.values() if not (folder / name).exists()]
    if missing:
        raise FontsMissing(f'Font files missing in {folder}: {", ".join(missing)}')
    pdf = FPDF(format='A4')
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(True, 15)
    for (script, style), name in FONT_FILES.items():
        pdf.add_font(script, style, str(folder / name))
    pdf.set_text_shaping(True)
    return pdf


def _cell(pdf, w, h, text, font='Latin', style='', size=9, align='L', border=0, fill=False, nl=False):
    pdf.set_font(font, style, size)
    pdf.cell(w, h, text, border=border, align=align, fill=fill,
             new_x=XPos.LMARGIN if nl else XPos.RIGHT, new_y=YPos.NEXT if nl else YPos.TOP)


def _bilingual(key):
    return LABELS[key]


def _info(pdf, x, y, key, value, label_w=36, value_w=52):
    en, hi = _bilingual(key)
    pdf.set_xy(x, y)
    _cell(pdf, label_w, 4, en, size=7.5)
    pdf.set_xy(x, y + 3.6)
    _cell(pdf, label_w, 4, hi, 'Deva', size=7)
    pdf.set_xy(x + label_w, y + 1)
    _cell(pdf, value_w, 6, value, style='B', size=9)


def _table(pdf, key, rows, total_key, total):
    en, hi = _bilingual(key)
    amount_en, amount_hi = _bilingual('amount')
    pdf.set_fill_color(230, 236, 245)
    _cell(pdf, 80, 7, en, style='B', size=9.5, fill=True)
    _cell(pdf, 65, 7, hi, 'Deva', 'B', 9, fill=True)
    _cell(pdf, 35, 7, amount_en, style='B', size=8.5, align='R', fill=True, nl=True)
    for code, name, amount in rows:
        _cell(pdf, 80, 6, name)
        _cell(pdf, 65, 6, LINE_HI.get(code, ''), 'Deva', size=8.5)
        _cell(pdf, 35, 6, inr(amount), align='R', nl=True)
    pdf.set_draw_color(120, 120, 120)
    pdf.line(15, pdf.get_y() + 0.5, 195, pdf.get_y() + 0.5)
    pdf.ln(1)
    t_en, t_hi = _bilingual(total_key)
    _cell(pdf, 80, 6.5, t_en, style='B')
    _cell(pdf, 65, 6.5, t_hi, 'Deva', 'B', 8.5)
    _cell(pdf, 35, 6.5, inr(total), style='B', align='R', nl=True)
    pdf.ln(3)


def render_payslip(slip, fonts_dir):
    pdf = _new_pdf(fonts_dir)
    pdf.set_title(f'Payslip {slip.employee_code} {slip.month:%b %Y}')
    pdf.set_author(slip.company_name)
    pdf.add_page()

    _cell(pdf, 0, 7, slip.company_name, style='B', size=14, align='C', nl=True)
    for line in slip.company_lines:
        _cell(pdf, 0, 4, line, size=8, align='C', nl=True)
    pdf.ln(2)
    en, hi = _bilingual('payslip')
    _cell(pdf, 115, 8, f'{en} - {slip.month:%B %Y}', style='B', size=12)
    _cell(pdf, 65, 8, hi, 'Deva', 'B', 12, align='R', nl=True)
    pdf.set_draw_color(120, 120, 120)
    pdf.line(15, pdf.get_y(), 195, pdf.get_y())
    pdf.ln(2)

    top = pdf.get_y()
    left = [('code', slip.employee_code), ('name', slip.name), ('designation', slip.designation or '-'),
            ('department', slip.department or '-'), ('joining', f'{slip.date_of_joining:%d %b %Y}')]
    right = [('pan', slip.pan or '-'), ('uan', slip.uan or '-'), ('bank', slip.bank or '-'),
             ('paid_days', f'{slip.paid_days.normalize():f}'), ('lop_days', f'{slip.lop_days.normalize():f}')]
    for i, ((lk, lv), (rk, rv)) in enumerate(zip(left, right)):
        _info(pdf, 15, top + i * 9, lk, lv)
        _info(pdf, 107, top + i * 9, rk, rv)
    pdf.set_y(top + len(left) * 9 + 2)

    _table(pdf, 'earnings', slip.earnings, 'gross', slip.gross)
    _table(pdf, 'deductions', slip.deductions, 'total_deductions', slip.total_deductions)

    n_en, n_hi = _bilingual('net_pay')
    pdf.set_fill_color(214, 234, 220)
    _cell(pdf, 80, 9, n_en, style='B', size=11, fill=True)
    _cell(pdf, 65, 9, n_hi, 'Deva', 'B', 10, fill=True)
    _cell(pdf, 35, 9, inr(slip.net_pay), style='B', size=11, align='R', fill=True, nl=True)
    _cell(pdf, 0, 6, rupees_in_words(slip.net_pay), size=8.5, nl=True)
    pdf.ln(3)

    if slip.employer:
        e_en, e_hi = _bilingual('employer')
        _cell(pdf, 0, 5, e_en, style='B', size=8, nl=True)
        _cell(pdf, 0, 5, e_hi, 'Deva', 'B', 8, nl=True)
        for code, name, amount in slip.employer:
            _cell(pdf, 80, 5, name, size=8)
            _cell(pdf, 65, 5, LINE_HI.get(code, ''), 'Deva', size=8)
            _cell(pdf, 35, 5, inr(amount), size=8, align='R', nl=True)

    pdf.set_y(-30)
    f_en, f_hi = _bilingual('footer')
    _cell(pdf, 0, 4, f_en, size=7.5, align='C', nl=True)
    _cell(pdf, 0, 4, f_hi, 'Deva', size=7.5, align='C', nl=True)
    _cell(pdf, 0, 4, f'Ref: {slip.reference}', size=7, align='C', nl=True)
    return bytes(pdf.output())