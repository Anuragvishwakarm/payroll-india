"""
Full and final settlement arithmetic. No database, no Django: plain values in, plain values out,
so it can be tested with hand-checked numbers. `rule` is a compliance SettlementRule (or anything
with the same attributes).
"""
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

ZERO = Decimal('0')
SERVICE_RULE_WAIVED = ('death', 'disability')   # the minimum-service rule does not apply


def paise(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def rupee(value):
    return Decimal(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP)


def completed_service(joining, exit_date):
    """(whole years, extra whole months) from the joining date to the end of the last working day."""
    end = exit_date + timedelta(days=1)
    months = (end.year - joining.year) * 12 + end.month - joining.month - (end.day < joining.day)
    return divmod(max(months, 0), 12)


def gratuity_years(years, extra_months, rule):
    """Years counted for the amount: a part year of `gratuity_round_months` or more counts as a full year."""
    return years + (1 if extra_months >= rule.gratuity_round_months else 0)


def gratuity_eligible(years, exit_reason, rule):
    return exit_reason in SERVICE_RULE_WAIVED or years >= rule.gratuity_min_years


def gratuity_statutory(wages, counted_years, rule):
    """Monthly wages x 15 / 26 x years, nearest rupee, limited to the cap."""
    amount = rupee(wages * rule.gratuity_days * counted_years / rule.gratuity_divisor)
    return min(amount, rule.gratuity_cap)


def gratuity_exempt(payable, statutory, rule):
    """Tax-free part: the least of what is paid, the statutory amount and the exemption limit."""
    return min(payable, statutory, rule.gratuity_exempt_limit)


def leave_days(available, cap=None, override=None):
    if override is not None:
        return override
    days = max(ZERO, available)
    return min(days, cap) if cap is not None else days


def leave_amount(days, wages, rule):
    return paise(days * wages / rule.leave_divisor)


def leave_exempt(amount, wages, rule):
    """Tax-free part: the least of the amount, the money limit and N months of wages."""
    return min(amount, rule.leave_exempt_limit, paise(wages * rule.leave_exempt_months))


def notice_recovery(required, served, monthly_gross, rule):
    """(unserved days, recovery amount)."""
    unserved = max(ZERO, required - served)
    return unserved, paise(unserved * monthly_gross / rule.notice_divisor)