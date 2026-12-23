from decimal import ROUND_HALF_UP, Decimal

from apps.compliance.services import statutory_wages

from .models import SalaryComponent, StructureLine

TWO = Decimal('0.01')
HUNDRED = Decimal('100')


def _q(value):
    return Decimal(value).quantize(TWO, rounding=ROUND_HALF_UP)


def build_breakdown(annual_ctc, lines):
    """Monthly amount per component code. Raises ValueError if the structure is invalid."""
    lines = list(lines)
    monthly = _q(Decimal(annual_ctc) / 12)
    amounts = {}

    for line in lines:
        code = line.component.code
        if line.calc_type == StructureLine.CalcType.FIXED:
            amounts[code] = _q(line.value)
        elif line.calc_type == StructureLine.CalcType.PERCENT_OF_CTC:
            amounts[code] = _q(monthly * line.value / HUNDRED)

    basic_lines = [l for l in lines if l.component.category == SalaryComponent.Category.BASIC]
    for line in lines:
        if line.calc_type == StructureLine.CalcType.PERCENT_OF_BASIC:
            if len(basic_lines) != 1 or basic_lines[0].component.code not in amounts:
                raise ValueError('A "% of basic" line needs exactly one basic component with a fixed or %-of-CTC amount.')
            amounts[line.component.code] = _q(amounts[basic_lines[0].component.code] * line.value / HUNDRED)

    balance_lines = [l for l in lines if l.calc_type == StructureLine.CalcType.BALANCE]
    if len(balance_lines) > 1:
        raise ValueError('Only one component can be the balance of CTC.')

    allocated = sum(amounts.values(), Decimal('0'))
    if balance_lines:
        remainder = monthly - allocated
        if remainder < 0:
            raise ValueError(f'Components total {allocated} which is more than monthly CTC {monthly}.')
        amounts[balance_lines[0].component.code] = remainder
    elif allocated != monthly:
        raise ValueError(f'Components total {allocated} but monthly CTC is {monthly}. Add a balance component.')

    return amounts


def analyze(annual_ctc, lines, on_date):
    """Breakdown plus the labour-code 50% wage check."""
    lines = list(lines)
    amounts = build_breakdown(annual_ctc, lines)
    wage_codes = {l.component.code for l in lines if l.component.is_wage}
    wages = sum((a for c, a in amounts.items() if c in wage_codes), Decimal('0'))
    excluded = sum((a for c, a in amounts.items() if c not in wage_codes), Decimal('0'))
    statutory = statutory_wages(wages, excluded, on_date)
    return {
        'monthly_ctc': sum(amounts.values(), Decimal('0')),
        'components': amounts,
        'wages': wages,
        'excluded_components': excluded,
        'statutory_wages': statutory,
        'wage_rule_ok': statutory == wages,
    }