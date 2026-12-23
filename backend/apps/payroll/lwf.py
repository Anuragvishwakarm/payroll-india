"""Labour Welfare Fund (LWF). Each company enters the rules for the states where it works; with no rule for a
state nothing is deducted. The employee share is a payslip deduction, the employer share an employer line."""
import calendar

from django.db.models import Q

from .models import LWFRule, PayrollRun

CLOSED = (PayrollRun.Status.APPROVED, PayrollRun.Status.LOCKED)


def active_rules(company_id, month):
    """The company's rules in force on the last day of `month` (the first of the month)."""
    month_end = month.replace(day=calendar.monthrange(month.year, month.month)[1])
    return list(LWFRule.objects.filter(company_id=company_id, effective_from__lte=month_end)
                .filter(Q(effective_to__isnull=True) | Q(effective_to__gte=month_end)))


def due(rules, state, gross, month_end):
    """The rule that applies to one employee this month, or None. Newest start date wins, then the higher band."""
    found = [r for r in rules
             if r.state == state and month_end.month in r.months and gross > r.wage_above
             and (r.wage_up_to is None or gross <= r.wage_up_to)]
    if not found:
        return None
    return max(found, key=lambda r: (r.effective_from, r.wage_above))


def closed_months(company_id, start, end, months):
    """Approved or locked payroll months in which a rule with these dates and due months would apply."""
    runs = PayrollRun.objects.filter(company_id=company_id, month__gte=start.replace(day=1), status__in=CLOSED)
    if end:
        runs = runs.filter(month__lte=end)
    return sorted(r.month for r in runs if r.month.month in (months or []))
