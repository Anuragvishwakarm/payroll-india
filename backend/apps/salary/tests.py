from datetime import date
from decimal import Decimal

from django.core.management import call_command
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.employees.models import Employee
from apps.organizations.models import Branch, Company

from .models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine
from .services import analyze, build_breakdown

Cat = SalaryComponent.Category
Calc = StructureLine.CalcType


class SalaryTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_statutory_rules')
        cls.company = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        cls.branch = Branch.objects.create(company=cls.company, name='Mumbai', state='Maharashtra')
        comp = lambda code, cat: SalaryComponent.objects.create(
            company=cls.company, code=code, name=code, category=cat)
        cls.basic, cls.hra = comp('BASIC', Cat.BASIC), comp('HRA', Cat.HRA)
        cls.conv, cls.special = comp('CONV', Cat.ALLOWANCE), comp('SPL', Cat.ALLOWANCE)

    def make_structure(self, name, basic_pct):
        s = SalaryStructure.objects.create(company=self.company, name=name)
        for comp, calc, value in [(self.basic, Calc.PERCENT_OF_CTC, basic_pct),
                                  (self.hra, Calc.PERCENT_OF_BASIC, 40),
                                  (self.conv, Calc.FIXED, 1600),
                                  (self.special, Calc.BALANCE, 0)]:
            StructureLine.objects.create(company=self.company, structure=s, component=comp,
                                         calc_type=calc, value=value)
        return s

    def lines(self, s):
        return s.lines.select_related('component')

    def test_breakdown_compliant_with_50_percent_basic(self):
        s = self.make_structure('Std', 50)
        amounts = build_breakdown(600000, self.lines(s))
        self.assertEqual(amounts['BASIC'], Decimal('25000.00'))
        self.assertEqual(amounts['HRA'], Decimal('10000.00'))
        self.assertEqual(amounts['SPL'], Decimal('13400.00'))
        self.assertTrue(analyze(600000, self.lines(s), date(2026, 12, 3))['wage_rule_ok'])

    def test_low_basic_is_flagged_and_added_back(self):
        s = self.make_structure('Low', 40)
        result = analyze(600000, self.lines(s), date(2026, 12, 3))
        self.assertFalse(result['wage_rule_ok'])
        self.assertEqual(result['wages'], Decimal('20000.00'))
        self.assertEqual(result['statutory_wages'], Decimal('25000.00'))

    def test_structure_without_balance_must_add_up(self):
        s = SalaryStructure.objects.create(company=self.company, name='Bad')
        StructureLine.objects.create(company=self.company, structure=s, component=self.basic,
                                     calc_type=Calc.FIXED, value=1000)
        with self.assertRaises(ValueError):
            build_breakdown(600000, self.lines(s))

    def test_assign_salary_through_api_and_history_is_append_only(self):
        s = self.make_structure('Std', 50)
        admin = User.objects.create_user('adm', password='x', company=self.company,
                                         role=User.Role.COMPANY_ADMIN)
        emp = Employee.objects.create(
            company=self.company, branch=self.branch, employee_code='E1', first_name='Asha',
            gender='F', date_of_birth=date(1995, 1, 1), date_of_joining=date(2025, 6, 1))
        self.client.force_authenticate(admin)
        res = self.client.post('/api/salary/employee-salaries/', {
            'employee': emp.id, 'structure': s.id, 'annual_ctc': '600000',
            'effective_from': '2026-04-01'}, format='json')
        self.assertEqual(res.status_code, 201, res.content)
        self.assertTrue(res.json()['breakdown']['wage_rule_ok'])
        row = EmployeeSalary.objects.get()
        self.assertEqual(self.client.patch(f'/api/salary/employee-salaries/{row.id}/', {}, format='json').status_code, 405)
        self.assertEqual(self.client.delete(f'/api/salary/employee-salaries/{row.id}/').status_code, 405)