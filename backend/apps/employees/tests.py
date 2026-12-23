from datetime import date

from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.organizations.models import Branch, Company

from .models import Employee


class EmployeeTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.c1 = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        cls.c2 = Company.objects.create(name='B', legal_name='B Ltd', state='Delhi')
        cls.b1 = Branch.objects.create(company=cls.c1, name='Mumbai', state='Maharashtra')
        cls.b2 = Branch.objects.create(company=cls.c2, name='Delhi', state='Delhi')
        cls.hr = User.objects.create_user('hr', password='x', company=cls.c1, role=User.Role.HR)
        cls.emp_user = User.objects.create_user('emp', password='x', company=cls.c1, role=User.Role.EMPLOYEE)

        def make(code, user=None):
            return Employee.objects.create(
                company=cls.c1, branch=cls.b1, employee_code=code, first_name=code, gender='M',
                date_of_birth=date(1990, 1, 1), date_of_joining=date(2025, 1, 1), user=user)
        cls.e1, cls.e2 = make('E1', cls.emp_user), make('E2')

    def payload(self, **extra):
        data = {'employee_code': 'E9', 'first_name': 'New', 'gender': 'M', 'date_of_birth': '1992-02-02',
                'date_of_joining': '2026-01-01', 'branch': self.b1.id}
        data.update(extra)
        return data

    def test_hr_can_create_and_company_is_stamped(self):
        self.client.force_authenticate(self.hr)
        res = self.client.post('/api/employees/', self.payload(), format='json')
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(Employee.objects.get(employee_code='E9').company, self.c1)

    def test_cannot_use_another_companys_branch(self):
        self.client.force_authenticate(self.hr)
        res = self.client.post('/api/employees/', self.payload(branch=self.b2.id), format='json')
        self.assertEqual(res.status_code, 400)

    def test_duplicate_employee_code_is_rejected(self):
        self.client.force_authenticate(self.hr)
        res = self.client.post('/api/employees/', self.payload(employee_code='E1'), format='json')
        self.assertEqual(res.status_code, 400)

    def test_employee_role_sees_only_own_record_and_cannot_write(self):
        self.client.force_authenticate(self.emp_user)
        codes = [e['employee_code'] for e in self.client.get('/api/employees/').json()]
        self.assertEqual(codes, ['E1'])
        self.assertEqual(self.client.post('/api/employees/', self.payload(), format='json').status_code, 403)

    def test_invalid_pan_and_ifsc_are_rejected(self):
        self.client.force_authenticate(self.hr)
        res = self.client.post('/api/employees/', self.payload(pan='BAD', ifsc='123'), format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('pan', res.json())
        self.assertIn('ifsc', res.json())