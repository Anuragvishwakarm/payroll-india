from rest_framework.test import APITestCase

from apps.accounts.models import User

from .models import Branch, Company


class TenantIsolationTests(APITestCase):
    def setUp(self):
        self.c1 = Company.objects.create(name='A', legal_name='A Pvt Ltd', state='Maharashtra')
        self.c2 = Company.objects.create(name='B', legal_name='B Pvt Ltd', state='Delhi')
        self.admin1 = User.objects.create_user(
            'a_admin', password='Pass12345!', company=self.c1, role=User.Role.COMPANY_ADMIN)
        self.emp1 = User.objects.create_user(
            'a_emp', password='Pass12345!', company=self.c1, role=User.Role.EMPLOYEE)
        Branch.objects.create(company=self.c2, name='Delhi HQ', state='Delhi')

    def test_admin_sees_only_own_company_branches(self):
        self.client.force_authenticate(self.admin1)
        self.client.post('/api/branches/', {'name': 'Mumbai', 'state': 'Maharashtra'}, format='json')
        res = self.client.get('/api/branches/')
        self.assertEqual([b['name'] for b in res.json()], ['Mumbai'])

    def test_employee_cannot_create_branch(self):
        self.client.force_authenticate(self.emp1)
        res = self.client.post('/api/branches/', {'name': 'X', 'state': 'Goa'}, format='json')
        self.assertEqual(res.status_code, 403)

    def test_login_returns_tokens_and_user(self):
        res = self.client.post('/api/auth/login/', {'username': 'a_admin', 'password': 'Pass12345!'}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertIn('access', res.json())
        self.assertEqual(res.json()['user']['role'], 'company_admin')