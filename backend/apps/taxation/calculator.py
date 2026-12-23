"""
Pure income-tax (TDS) arithmetic. No database, no Django: everything comes in as plain values,
so it can be tested with hand-checked numbers.
"""
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal('0')
HUNDRED = Decimal('100')
TEN = Decimal('10')
OLD, NEW = 'old', 'new'


def round_rupee(value):
    return Decimal(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP)


def round_ten(value):
    """Taxable income is rounded to the nearest 10 rupees."""
    return (Decimal(value) / TEN).quantize(Decimal('1'), rounding=ROUND_HALF_UP) * TEN


@dataclass
class RegimeRules:
    standard_deduction: Decimal
    rebate_limit: Decimal
    rebate_max: Decimal
    marginal_relief: bool
    cess_rate: Decimal
    slabs: dict      # age group -> [(above, up_to or None, rate)]
    surcharge: list  # [(above, up_to or None, rate)]
    rule_id: int = 0


@dataclass
class DeductionRule:
    code: str
    limit: Decimal | None
    old: bool
    new: bool


@dataclass
class TdsContext:
    """Everything about one employee's tax position that is not in the monthly pay calculation."""
    tax_year: int                 # 2026 means April 2026 to March 2027
    regime: str
    age_group: str                # general, senior, super_senior
    rules: RegimeRules
    deduction_rules: dict         # code -> DeductionRule
    declarations: dict = field(default_factory=dict)   # code -> amount counted this month
    adjustments: dict = field(default_factory=dict)    # first-of-month -> one-off taxable amount (this month onward)
    opening_income: Decimal = ZERO
    opening_tds: Decimal = ZERO
    opening_pf: Decimal = ZERO
    opening_pt: Decimal = ZERO
    ytd_income: Decimal = ZERO    # earlier approved payslips of this tax year
    ytd_tds: Decimal = ZERO
    ytd_pf: Decimal = ZERO
    ytd_pt: Decimal = ZERO
    warnings: list = field(default_factory=list)
    rule_refs: dict = field(default_factory=dict)


@dataclass
class TdsResult:
    tds: Decimal
    annual_tax: Decimal
    taxable_income: Decimal
    warnings: list
    details: dict


def slab_tax(income, slabs):
    total = ZERO
    for above, up_to, rate in sorted(slabs, key=lambda s: s[0]):
        if income <= above:
            break
        top = income if up_to is None else min(income, up_to)
        total += (top - above) * rate / HUNDRED
    return total


def surcharge_tier(income, tiers):
    """(lower threshold, rate) of the surcharge tier the income falls in; (0, 0) if none."""
    for above, up_to, rate in tiers:
        if income > above and (up_to is None or income <= up_to):
            return above, rate
    return ZERO, ZERO


def tax_before_surcharge(income, rules, slabs):
    """Slab tax less the section 87A rebate, including marginal relief just above the rebate limit."""
    tax = slab_tax(income, slabs)
    if income <= rules.rebate_limit:
        return tax - min(tax, rules.rebate_max)
    if rules.marginal_relief and rules.rebate_max > 0:
        tax = min(tax, income - rules.rebate_limit)
    return tax


def tax_with_surcharge(income, rules, slabs):
    """Returns (tax before surcharge, surcharge after marginal relief)."""
    tax = tax_before_surcharge(income, rules, slabs)
    threshold, rate = surcharge_tier(income, rules.surcharge)
    if rate == 0:
        return tax, ZERO
    total = tax * (HUNDRED + rate) / HUNDRED
    below_rate = surcharge_tier(threshold, rules.surcharge)[1]          # rate that applies at the threshold itself
    at_threshold = tax_before_surcharge(threshold, rules, slabs) * (HUNDRED + below_rate) / HUNDRED
    total = min(total, at_threshold + (income - threshold))             # marginal relief
    return tax, total - tax


def annual_tax_on(taxable_income, rules, age_group):
    """Returns (rounded annual tax, tax, surcharge, cess)."""
    slabs = rules.slabs.get(age_group) or rules.slabs['general']
    tax, surcharge = tax_with_surcharge(taxable_income, rules, slabs)
    cess = (tax + surcharge) * rules.cess_rate / HUNDRED
    return round_rupee(tax + surcharge + cess), tax, surcharge, cess


def chapter_via_deductions(regime, declarations, pf_total, deduction_rules):
    """Allowed deduction per category. Employee PF counts towards 80C."""
    allowed, unknown = {}, [c for c in declarations if c not in deduction_rules]
    for code, rule in deduction_rules.items():
        if not (rule.old if regime == OLD else rule.new):
            continue
        amount = Decimal(declarations.get(code, ZERO))
        if code == '80C':
            amount += pf_total
        if rule.limit is not None:
            amount = min(amount, rule.limit)
        if amount > 0:
            allowed[code] = amount
    return allowed, unknown


def months_after(month, last_month):
    """First-of-month dates after `month` up to and including `last_month`."""
    out, y, m = [], month.year, month.month
    while True:
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
        d = date(y, m, 1)
        if d > last_month:
            return out
        out.append(d)


def compute_tds(ctx, month, month_income, future_income, future_months, pf_now, pt_now):
    """
    month_income    taxable pay of this month (already includes this month's one-off items)
    future_income   recurring taxable pay of the months after this one (list of amounts)
    future_months   the first-of-month dates of those months
    pf_now, pt_now  this month's employee PF and professional tax (repeated for later months)
    """
    rules, regime = ctx.rules, ctx.regime
    later_months = set(future_months)
    future_adjustments = sum((a for m, a in ctx.adjustments.items() if m in later_months), ZERO)
    gross = (ctx.opening_income + ctx.ytd_income + month_income
             + sum(future_income, ZERO) + future_adjustments)

    later = len(future_months)
    pf_total = ctx.opening_pf + ctx.ytd_pf + pf_now * (1 + later)
    pt_total = ctx.opening_pt + ctx.ytd_pt + pt_now * (1 + later)

    standard = min(rules.standard_deduction, gross)
    professional_tax = pt_total if regime == OLD else ZERO
    via, unknown = chapter_via_deductions(regime, ctx.declarations, pf_total, ctx.deduction_rules)
    taxable = round_ten(max(ZERO, gross - standard - professional_tax - sum(via.values(), ZERO)))

    annual, tax, surcharge, cess = annual_tax_on(taxable, rules, ctx.age_group)
    remaining = 1 + later
    balance = annual - ctx.opening_tds - ctx.ytd_tds
    tds = max(ZERO, round_rupee(balance / remaining))

    warnings = list(ctx.warnings)
    if unknown:
        warnings.append(f'Declarations ignored (unknown category): {", ".join(sorted(unknown))}.')
    if balance < 0:
        warnings.append(f'TDS already deducted exceeds the projected annual tax by {-balance}. No TDS this month.')

    details = {
        'tax_year': f'{ctx.tax_year}-{str(ctx.tax_year + 1)[-2:]}', 'regime': regime, 'age_group': ctx.age_group,
        'gross_income': gross, 'standard_deduction': standard, 'professional_tax': professional_tax,
        'chapter_via': via, 'taxable_income': taxable, 'tax': tax, 'surcharge': surcharge, 'cess': cess,
        'annual_tax': annual, 'tds_already_deducted': ctx.opening_tds + ctx.ytd_tds,
        'months_remaining': remaining,
    }
    return TdsResult(tds=tds, annual_tax=annual, taxable_income=taxable, warnings=warnings, details=details)