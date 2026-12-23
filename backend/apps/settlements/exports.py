"""Turns an approved or locked settlement into files."""
import re

from apps.payroll import files as payroll_files
from apps.payroll.exports import fonts_dir
from apps.payroll.files import ExportError  # noqa: F401  (re-exported for the views)
from apps.payroll.pdf import FontsMissing  # noqa: F401

from . import pdf
from .models import Settlement

FINAL = (Settlement.Status.APPROVED, Settlement.Status.LOCKED)


def require_final(settlement):
    if settlement.status not in FINAL:
        raise ExportError('Files can only be made for approved or locked settlements.')


def _clean(text):
    return re.sub(r'[^A-Za-z0-9_-]', '_', text)


def _company_lines(company):
    lines = [str(v) for v in (company.address, company.state) if v]
    lines += [f'{label}: {v}' for label, v in (('PAN', company.pan), ('TAN', company.tan)) if v]
    return lines


def statement_data(s):
    emp, company = s.employee, s.company
    rows = {'earning': [], 'deduction': []}
    for line in s.lines.all():
        rows[line.kind].append((line.code, line.name, line.amount))
    bank = ', '.join(part for part in (
        emp.bank_name, f'ending {emp.account_number[-4:]}' if emp.account_number else '') if part)
    return pdf.StatementData(
        company_name=company.legal_name or company.name, company_lines=_company_lines(company),
        reference=f'FNF-{s.id}', employee_code=emp.employee_code, name=emp.full_name,
        designation=emp.designation.name if emp.designation_id else '',
        department=emp.department.name if emp.department_id else '', pan=emp.pan, bank=bank,
        date_of_joining=emp.date_of_joining, exit_date=s.exit_date, exit_reason=s.get_exit_reason_display(),
        service=f'{s.details.get("service_years", 0)} years {s.details.get("service_months", 0)} months',
        earnings=rows['earning'], deductions=rows['deduction'], gross=s.gross_earnings,
        total_deductions=s.total_deductions, net_payable=s.net_payable)


def statement_pdf(s):
    """(bytes, file name, count)"""
    require_final(s)
    return (pdf.render_statement(statement_data(s), fonts_dir()),
            f'fnf_statement_{_clean(s.employee.employee_code)}.pdf', 1)


def bank_file(s):
    """(bytes, file name, count). One transfer to the employee; nothing to pay means no file."""
    require_final(s)
    if s.net_payable <= 0:
        raise ExportError('There is no amount to pay the employee in this settlement.')
    emp = s.employee
    entry = payroll_files.BankEntry(emp.employee_code, emp.full_name, emp.account_number, emp.ifsc,
                                    emp.bank_name, s.net_payable)
    content = payroll_files.bank_csv([entry], f'Settlement {emp.employee_code}')
    return content, f'fnf_bank_transfer_{_clean(emp.employee_code)}.csv', 1

def bank_file_batch(settlements, month):
    """(bytes, file name, count). One transfer file for every approved or locked settlement whose final month is
    `month` (the 1st) and that has an amount to pay. Refuses to build if anyone's bank details are incomplete."""
    chosen = list(settlements.filter(status__in=FINAL, final_month=month, net_payable__gt=0)
                  .select_related('employee').order_by('employee__employee_code'))
    if not chosen:
        raise ExportError(f'No approved settlement with an amount to pay for {month:%B %Y}.')
    entries = [payroll_files.BankEntry(s.employee.employee_code, s.employee.full_name, s.employee.account_number,
                                       s.employee.ifsc, s.employee.bank_name, s.net_payable) for s in chosen]
    content = payroll_files.bank_csv(entries, f'Settlement {month:%b %Y}')
    return content, f'fnf_bank_transfer_{month:%Y-%m}.csv', len(entries)
