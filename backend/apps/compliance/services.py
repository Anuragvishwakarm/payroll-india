from decimal import ROUND_HALF_UP, Decimal
from .models import SettlementRule
from django.db.models import Q

TWO_PLACES = Decimal('0.01')
from .models import (ESIRule, IncomeTaxRegimeRule, IncomeTaxSlab, LabourCodeRule, PFRule,
                     ProfessionalTaxSlab, SurchargeSlab, TaxDeductionRule)

class RuleNotFound(Exception):
    pass
def get_settlement_rule(on_date):
    return _latest(SettlementRule.objects, 'settlement', on_date)

def _latest(queryset, label, on_date):
    rule = queryset.active_on(on_date).order_by('-effective_from').first()
    if rule is None:
        raise RuleNotFound(f'No {label} rule effective on {on_date}')
    return rule


def get_pf_rule(on_date):
    return _latest(PFRule.objects, 'PF', on_date)


def get_esi_rule(on_date):
    return _latest(ESIRule.objects, 'ESI', on_date)


def get_labour_code_rule(on_date):
    return _latest(LabourCodeRule.objects, 'labour code', on_date)


def get_tax_regime_rule(regime, on_date):
    return _latest(IncomeTaxRegimeRule.objects.filter(regime=regime), f'{regime} regime', on_date)


def get_tax_slabs(regime, on_date, age_group='general'):
    """Slabs of the newest rule set that is active on the date."""
    slabs = IncomeTaxSlab.objects.active_on(on_date).filter(regime=regime, age_group=age_group)
    newest = slabs.order_by('-effective_from').values_list('effective_from', flat=True).first()
    if newest is None:
        raise RuleNotFound(f'No {regime} {age_group} tax slabs effective on {on_date}')
    return list(slabs.filter(effective_from=newest).order_by('above'))


def get_surcharge_slabs(regime, on_date):
    slabs = SurchargeSlab.objects.active_on(on_date).filter(regime=regime)
    newest = slabs.order_by('-effective_from').values_list('effective_from', flat=True).first()
    if newest is None:
        raise RuleNotFound(f'No {regime} surcharge slabs effective on {on_date}')
    return list(slabs.filter(effective_from=newest).order_by('above'))


def get_deduction_rules(on_date):
    """code -> newest rule active on the date."""
    found = {}
    for rule in TaxDeductionRule.objects.active_on(on_date).order_by('effective_from'):
        found[rule.code] = rule
    if not found:
        raise RuleNotFound(f'No tax deduction rules effective on {on_date}')
    return found

def professional_tax(state, gender, monthly_gross, on_date):
    """Monthly PT in rupees. States with no slabs (for example Delhi) return 0."""
    monthly_gross = Decimal(monthly_gross)
    in_state = ProfessionalTaxSlab.objects.active_on(on_date).filter(state=state)
    slabs = in_state.filter(gender=gender)
    if not slabs.exists():
        slabs = in_state.filter(gender=ProfessionalTaxSlab.Gender.ALL)
    slab = (
        slabs.filter(above__lt=monthly_gross)
        .filter(Q(up_to__isnull=True) | Q(up_to__gte=monthly_gross))
        .order_by('-effective_from', '-above')
        .first()
    )
    if slab is None:
        return Decimal('0')
    if on_date.month == 2 and slab.february_amount is not None:
        return slab.february_amount
    return slab.monthly_amount


def statutory_wages(wages, excluded_components, on_date):
    """
    Labour-code 50% rule. `wages` = basic + DA (+ retaining allowance).
    `excluded_components` = HRA, conveyance, special allowance and similar.
    If excluded items exceed the floor share of total remuneration,
    the excess is added back to wages for PF, gratuity and similar calculations.
    """
    rule = get_labour_code_rule(on_date)
    wages = Decimal(wages)
    excluded = Decimal(excluded_components)
    allowed_excluded = (wages + excluded) * (Decimal('100') - rule.wage_floor_percent) / Decimal('100')
    excess = max(Decimal('0'), excluded - allowed_excluded)
    return (wages + excess).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)