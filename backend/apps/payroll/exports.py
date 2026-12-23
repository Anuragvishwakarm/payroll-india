"""Turns saved payslips into files. Only approved or locked runs are ever exported."""
import re
from pathlib import Path

from django.conf import settings

from . import files, pdf
from .files import ExportError  # noqa: F401  (re-exported for the views)
from .models import PayrollRun, PayslipLine
from .pdf import FontsMissing  # noqa: F401

FINAL = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)
Kind = PayslipLine.Kind
HEADER_FIELDS = (('address', ''), ('state', ''), ('pan', 'PAN'), ('tan', 'TAN'))  # shown only if the company has them


def fonts_dir():
    return Path(getattr(settings, 'PAYSLIP_FONT_DIR', Path(settings.BASE_DIR) / 'assets' / 'fonts'))


def require_final(run):
    if run.status not in FINAL:
        raise ExportError('Files can only be made for approved or locked payroll runs.')


def _company_lines(company):
    lines = []
    for attr, label in HEADER_FIELDS:
        value = getattr(company, attr, '')
        if value:
            lines.append(f'{label}: {value}' if label else str(value))
    return lines


def _slips(run):
    return (run.payslips
            .select_related('employee__designation', 'employee__department', 'employee__branch', 'company')
            .prefetch_related('lines').order_by('employee__employee_code'))


def _clean(text):
    return re.sub(r'[^A-Za-z0-9_-]', '_', text)


def slip_data(payslip):
    emp, company = payslip.employee, payslip.company
    lines = {Kind.EARNING: [], Kind.DEDUCTION: [], Kind.EMPLOYER: []}
    for line in payslip.lines.all():
        lines[line.kind].append((line.code, line.name, line.amount))
    bank = ', '.join(part for part in (
        emp.bank_name, f'ending {emp.account_number[-4:]}' if emp.account_number else '') if part)
    return pdf.SlipData(
        company_name=company.legal_name or company.name, company_lines=_company_lines(company),
        month=payslip.run.month, reference=f'PS-{payslip.run_id}-{payslip.id}',
        employee_code=emp.employee_code, name=emp.full_name,
        designation=emp.designation.name if emp.designation_id else '',
        department=emp.department.name if emp.department_id else '',
        pan=emp.pan, uan=emp.uan, bank=bank, date_of_joining=emp.date_of_joining,
        paid_days=payslip.paid_days, lop_days=payslip.lop_days,
        earnings=lines[Kind.EARNING], deductions=lines[Kind.DEDUCTION], employer=lines[Kind.EMPLOYER],
        gross=payslip.gross_earnings, total_deductions=payslip.total_deductions, net_pay=payslip.net_pay)


def payslip_filename(payslip):
    return f'payslip_{_clean(payslip.employee.employee_code)}_{payslip.run.month:%Y-%m}.pdf'


def payslip_pdf(payslip):
    require_final(payslip.run)
    return pdf.render_payslip(slip_data(payslip), fonts_dir())


def run_zip(run):
    """(bytes, file name, count)"""
    require_final(run)
    items = [(payslip_filename(p), pdf.render_payslip(slip_data(p), fonts_dir())) for p in _slips(run)]
    if not items:
        raise ExportError('This run has no payslips.')
    return files.zip_files(items), f'payslips_{run.month:%Y-%m}.zip', len(items)


def bank_file(run):
    """(bytes, file name, count). Employees with zero net pay are skipped."""
    require_final(run)
    entries = [files.BankEntry(p.employee.employee_code, p.employee.full_name, p.employee.account_number,
                               p.employee.ifsc, p.employee.bank_name, p.net_pay)
               for p in _slips(run) if p.net_pay > 0]
    if not entries:
        raise ExportError('No employee has net pay to transfer in this run.')
    content = files.bank_csv(entries, f'Salary {run.month:%b %Y}')
    return content, f'bank_transfer_{run.month:%Y-%m}.csv', len(entries)


def salary_register(run):
    """(bytes, file name, count)"""
    require_final(run)
    rows = []
    for p in _slips(run):
        emp = p.employee
        rows.append(files.RegisterRow(
            emp.employee_code, emp.full_name, emp.designation.name if emp.designation_id else '',
            emp.department.name if emp.department_id else '', p.paid_days, p.lop_days,
            [(l.kind, l.code, l.name, l.amount) for l in p.lines.all()],
            p.gross_earnings, p.total_deductions, p.net_pay, p.employer_contributions))
    if not rows:
        raise ExportError('This run has no payslips.')
    company = run.company
    content = files.register_xlsx(f'{company.legal_name or company.name} - Salary register',
                                  f'{run.month:%B %Y} - {run.get_status_display()}', rows)
    return content, f'salary_register_{run.month:%Y-%m}.xlsx', len(rows)