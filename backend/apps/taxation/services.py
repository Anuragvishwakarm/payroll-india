import calendar
from collections import defaultdict
from datetime import date
from decimal import Decimal
from django.utils import timezone
from django.conf import settings
from django.db import transaction
from django.db.models import Sum

from apps.compliance import services as compliance
from apps.payroll.models import PayrollRun, PayslipLine

from . import calculator as calc
from .models import (InvestmentDeclaration, RegimeChoice, TaxableAdjustment, TaxOpeningBalance,
                     TdsComputation)

ZERO = Decimal('0')
APPROVED = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)


class TaxationError(Exception):
    pass


def tax_year_of(month):
    return month.year if month.month >= 4 else month.year - 1


def add_month(d):
    return date(d.year + (d.month == 12), d.month % 12 + 1, 1)


def age_on(born, on):
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def age_group(born, tax_year):
    """Senior citizen status is decided by age on the last day of the tax year."""
    age = age_on(born, date(tax_year + 1, 3, 31))
    return 'super_senior' if age >= 80 else 'senior' if age >= 60 else 'general'


def proof_cutoff_reached(month):
    """From this month of the tax year (default January) only verified declarations count."""
    cutoff = getattr(settings, 'TDS_PROOF_CUTOFF_MONTH', 1)
    return (month.month - 4) % 12 >= (cutoff - 4) % 12


def effective_amount(declaration, month):
    if proof_cutoff_reached(month):
        return declaration.verified_amount or ZERO
    return declaration.declared_amount


def json_safe(value):
    if isinstance(value, dict):
        return {str(k): json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v) for v in value]
    if isinstance(value, (Decimal, date)):
        return str(value)
    return value


def load_rules(on_date):
    regimes = {}
    for regime in (calc.NEW, calc.OLD):
        rule = compliance.get_tax_regime_rule(regime, on_date)
        groups = ['general'] + (['senior', 'super_senior'] if regime == calc.OLD else [])
        slabs = {g: [(s.above, s.up_to, s.rate) for s in compliance.get_tax_slabs(regime, on_date, g)]
                 for g in groups}
        surcharge = [(s.above, s.up_to, s.rate) for s in compliance.get_surcharge_slabs(regime, on_date)]
        regimes[regime] = calc.RegimeRules(
            rule.standard_deduction, rule.rebate_income_limit, rule.rebate_max, rule.rebate_marginal_relief,
            rule.cess_rate, slabs, surcharge, rule.id)
    deductions = {code: calc.DeductionRule(code, r.annual_limit, r.allowed_old, r.allowed_new)
                  for code, r in compliance.get_deduction_rules(on_date).items()}
    return regimes, deductions


def _missing_months(employee, month, tax_year, opening, done):
    start = max(date(tax_year, 4, 1), employee.date_of_joining.replace(day=1))
    if opening is not None:
        if opening.covers_through is None:
            return []
        start = max(start, add_month(opening.covers_through))
    missing, m = [], start
    while m < month:
        if m not in done:
            missing.append(m)
        m = add_month(m)
    return missing


def build_contexts(company, employees, month):
    """employee id -> TdsContext. Raises RuleNotFound when income tax rules are not seeded."""
    ty = tax_year_of(month)
    ty_first, ty_last = date(ty, 4, 1), date(ty + 1, 3, 1)
    month_end = month.replace(day=calendar.monthrange(month.year, month.month)[1])
    regimes, deduction_rules = load_rules(month_end)
    ids = [e.id for e in employees]
    mine = dict(company=company, tax_year=ty, employee_id__in=ids)

    choices = {c.employee_id: c.regime for c in RegimeChoice.objects.filter(**mine)}
    openings = {o.employee_id: o for o in TaxOpeningBalance.objects.filter(**mine)}
    declared = defaultdict(dict)
    for d in InvestmentDeclaration.objects.filter(**mine):
        declared[d.employee_id][d.category] = effective_amount(d, month)
    adjustments = defaultdict(lambda: defaultdict(lambda: ZERO))
    for a in TaxableAdjustment.objects.filter(company=company, employee_id__in=ids,
                                              month__gte=month, month__lte=ty_last):
        adjustments[a.employee_id][a.month] += a.amount

    income, tds, done = defaultdict(lambda: ZERO), defaultdict(lambda: ZERO), defaultdict(set)
    for c in TdsComputation.objects.filter(company=company, tax_year=ty, month__lt=month, employee_id__in=ids,
                                           payslip__run__status__in=APPROVED):
        income[c.employee_id] += c.taxable_income_month
        tds[c.employee_id] += c.tds_amount
        done[c.employee_id].add(c.month)

    paid = defaultdict(lambda: ZERO)
    for row in (PayslipLine.objects
                .filter(company=company, code__in=('PF', 'PT'), payslip__run__status__in=APPROVED,
                        payslip__run__month__gte=ty_first, payslip__run__month__lt=month,
                        payslip__employee_id__in=ids)
                .values('payslip__employee_id', 'code').annotate(total=Sum('amount'))):
        paid[(row['payslip__employee_id'], row['code'])] = row['total']

    contexts = {}
    for e in employees:
        regime = choices.get(e.id, e.tax_regime)
        opening = openings.get(e.id)
        warnings = []
        if not e.pan:
            warnings.append('PAN is missing. A higher TDS rate may apply; it is not applied here.')
        missing = _missing_months(e, month, ty, opening, done[e.id])
        if missing:
            warnings.append('TDS may be inaccurate: no approved payroll or opening balance for '
                            + ', '.join(f'{m:%b %Y}' for m in missing) + '.')
        contexts[e.id] = calc.TdsContext(
            tax_year=ty, regime=regime,
            age_group=age_group(e.date_of_birth, ty) if regime == calc.OLD else 'general',
            rules=regimes[regime], deduction_rules=deduction_rules, declarations=declared[e.id],
            adjustments=dict(adjustments[e.id]),
            opening_income=opening.taxable_income if opening else ZERO,
            opening_tds=opening.tds_deducted if opening else ZERO,
            opening_pf=opening.pf_paid if opening else ZERO,
            opening_pt=opening.pt_paid if opening else ZERO,
            ytd_income=income[e.id], ytd_tds=tds[e.id],
            ytd_pf=paid[(e.id, 'PF')], ytd_pt=paid[(e.id, 'PT')],
            warnings=warnings, rule_refs={'income_tax_rule': regimes[regime].rule_id})
    return contexts


def save_computations(run, built):
    """built = [(unsaved-or-saved payslip, engine Result)] after the payslips were created."""
    rows = []
    for payslip, result in built:
        info = result.tds_info
        if not info:
            continue
        rows.append(TdsComputation(
            company=run.company, payslip=payslip, employee_id=payslip.employee_id, tax_year=info['tax_year'],
            month=run.month, regime=info['regime'], taxable_income_month=info['taxable_month'],
            taxable_income_annual=info['taxable_income'], annual_tax=info['annual_tax'],
            tds_amount=info['tds'], details=json_safe(info['details'])))
    TdsComputation.objects.bulk_create(rows)

def regime_locked(employee, tax_year):
    """True once any payslip of the tax year is approved."""
    return TdsComputation.objects.filter(employee=employee, tax_year=tax_year,
                                         payslip__run__status__in=APPROVED).exists()


@transaction.atomic
def verify_declaration(declaration, user, amount=None, note=''):
    """Accept the declared amount, or a lower verified amount after checking the proof."""
    d = _locked_declaration(declaration)
    amount = d.declared_amount if amount is None else amount
    if amount < 0 or amount > d.declared_amount:
        raise TaxationError('The verified amount must be between zero and the declared amount.')
    d.status, d.verified_amount, d.verifier_note = InvestmentDeclaration.Status.VERIFIED, amount, note[:255]
    d.verified_by, d.verified_at = user, timezone.now()
    d.save()
    return d

@transaction.atomic
def reject_declaration(declaration, user, note):
    if not note.strip():
        raise TaxationError('Give a reason for rejecting this declaration.')
    d = _locked_declaration(declaration)
    d.status, d.verified_amount, d.verifier_note = InvestmentDeclaration.Status.REJECTED, ZERO, note[:255]
    d.verified_by, d.verified_at = user, timezone.now()
    d.save()
    return d

@transaction.atomic
def unverify_declaration(declaration):
    """Back to pending, so the employee can edit the line again."""
    d = _locked_declaration(declaration)
    if d.status == InvestmentDeclaration.Status.PENDING:
        raise TaxationError('This declaration is already pending.')
    d.status, d.verified_amount = InvestmentDeclaration.Status.PENDING, None
    d.verified_by, d.verified_at = None, None
    d.save()
    return d

@transaction.atomic
def set_regime(company, employee, tax_year, regime):
    """The regime can change until the first approved payslip of the tax year."""
    if regime_locked(employee, tax_year):
        raise TaxationError('Payroll is already approved for this tax year; the regime can no longer change.')
    obj, _ = RegimeChoice.objects.update_or_create(
        company=company, employee=employee, tax_year=tax_year, defaults={'regime': regime})
    return obj



def _locked_declaration(declaration):
    return InvestmentDeclaration.objects.select_for_update(of=('self',)).select_related('employee').get(
        pk=declaration.pk)


def inputs_changed(company, month, after):
    """True if any tax input was added or edited after the run was calculated."""
    ty = tax_year_of(month)
    same_year = dict(company=company, tax_year=ty, updated_at__gt=after)
    return (InvestmentDeclaration.objects.filter(**same_year).exists()
            or TaxOpeningBalance.objects.filter(**same_year).exists()
            or RegimeChoice.objects.filter(**same_year).exists()
            or TaxableAdjustment.objects.filter(company=company, month__gte=date(ty, 4, 1),
                                                month__lte=date(ty + 1, 3, 1), updated_at__gt=after).exists())