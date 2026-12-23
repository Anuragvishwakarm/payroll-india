from datetime import date
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase

from .models import PFRule
from .services import (RuleNotFound, get_pf_rule, get_tax_slabs, professional_tax,
                       statutory_wages)

TODAY = date(2026, 12, 3)


class RulesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_statutory_rules')

    def test_seed_is_safe_to_rerun(self):
        call_command('seed_statutory_rules')
        self.assertEqual(PFRule.objects.count(), 1)

    def test_pf_ceiling(self):
        self.assertEqual(get_pf_rule(TODAY).wage_ceiling, Decimal('15000'))

    def test_newer_rule_wins_after_its_start_date(self):
        PFRule.objects.create(
            effective_from=date(2027, 4, 1), employee_rate=12, employer_epf_rate=Decimal('3.67'),
            employer_eps_rate=Decimal('8.33'), edli_rate=Decimal('0.5'), admin_rate=Decimal('0.5'),
            wage_ceiling=25000)
        self.assertEqual(get_pf_rule(TODAY).wage_ceiling, Decimal('15000'))
        self.assertEqual(get_pf_rule(date(2027, 5, 1)).wage_ceiling, Decimal('25000'))

    def test_no_rule_before_data_starts(self):
        with self.assertRaises(RuleNotFound):
            get_pf_rule(date(2000, 1, 1))

    def test_maharashtra_pt_men(self):
        pt = lambda gross, d=TODAY: professional_tax('Maharashtra', 'M', gross, d)
        self.assertEqual(pt(7500), 0)
        self.assertEqual(pt(7500.50), 175)
        self.assertEqual(pt(10000), 175)
        self.assertEqual(pt(25000), 200)
        self.assertEqual(pt(25000, date(2027, 2, 15)), 300)

    def test_maharashtra_pt_women(self):
        self.assertEqual(professional_tax('Maharashtra', 'F', 25000, TODAY), 0)
        self.assertEqual(professional_tax('Maharashtra', 'F', 30000, TODAY), 200)

    def test_state_without_pt_returns_zero(self):
        self.assertEqual(professional_tax('Delhi', 'M', 90000, TODAY), 0)

    def test_fifty_percent_rule_adds_back_excess_allowances(self):
        # wages 40,000 + allowances 60,000 = 100,000; allowances may be 50,000, so 10,000 is added back
        self.assertEqual(statutory_wages(40000, 60000, TODAY), Decimal('50000.00'))
        # already compliant: wages 50,000 + allowances 50,000
        self.assertEqual(statutory_wages(50000, 50000, TODAY), Decimal('50000.00'))

    def test_new_regime_has_seven_slabs(self):
        self.assertEqual(len(get_tax_slabs('new', TODAY)), 7)