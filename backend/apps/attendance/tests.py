from datetime import date
from decimal import Decimal

from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.employees.models import Employee
from apps.organizations.models import Branch, Company

from .models import LeaveBalance, LeaveRequest, LeaveType, MonthlyAttendance
from .services import grant_leave_year

BASE = '/api/attendance/'


class AttendanceTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = Company.objects.create(name='A', legal_name='A Ltd', state='Maharashtra')
        branch = Branch.objects.create(company=cls.company, name='Mumbai', state='Maharashtra')
        cls.hr = User.objects.create_user('hr', password='x', company=cls.company, role=User.Role.HR)
        cls.emp_user = User.objects.create_user('emp', password='x', company=cls.company,
                                                role=User.Role.EMPLOYEE)

        def make(code, user=None):
            return Employee.objects.create(
                company=cls.company, branch=branch, employee_code=code, first_name=code, gender='M',
                date_of_birth=date(1990, 1, 1), date_of_joining=date(2025, 1, 1), user=user)
        cls.e1, cls.e2 = make('E1', cls.emp_user), make('E2')
        cls.cl = LeaveType.objects.create(company=cls.company, code='CL', name='Casual leave',
                                          annual_quota=12, carry_forward_limit=5)
        cls.lwp = LeaveType.objects.create(company=cls.company, code='LWP', name='Leave without pay',
                                           is_paid=False)

    def balance(self, employee, credited, year=2026, used=0):
        return LeaveBalance.objects.create(company=self.company, employee=employee, leave_type=self.cl,
                                           leave_year=year, credited=credited, used=used)

    def apply(self, start='2026-12-10', end='2026-12-11', days='2', leave_type=None):
        return self.client.post(BASE + 'leave-requests/', {
            'leave_type': (leave_type or self.cl).id, 'from_date': start, 'to_date': end, 'days': days,
        }, format='json')

    def test_grant_caps_carry_forward(self):
        self.balance(self.e1, credited=12, year=2025, used=2)  # 10 left, cap is 5
        self.assertEqual(grant_leave_year(self.company, 2026), 2)  # CL for E1 and E2; LWP is unpaid
        mine = LeaveBalance.objects.get(employee=self.e1, leave_year=2026)
        self.assertEqual((mine.opening, mine.available), (Decimal('5'), Decimal('17')))
        self.assertEqual(grant_leave_year(self.company, 2026), 0)  # safe to re-run

    def test_approve_deducts_and_cancel_restores(self):
        bal = self.balance(self.e1, credited=12)
        self.client.force_authenticate(self.emp_user)
        res = self.apply()
        self.assertEqual(res.status_code, 201, res.content)
        self.assertEqual(res.json()['status'], 'pending')
        leave_id = res.json()['id']
        self.client.force_authenticate(self.hr)
        self.assertEqual(self.client.post(f'{BASE}leave-requests/{leave_id}/approve/').status_code, 200)
        bal.refresh_from_db()
        self.assertEqual(bal.used, Decimal('2'))
        self.assertEqual(self.client.post(f'{BASE}leave-requests/{leave_id}/cancel/').status_code, 200)
        bal.refresh_from_db()
        self.assertEqual(bal.used, Decimal('0'))

    def test_insufficient_balance_blocks_approval(self):
        self.balance(self.e1, credited=1)
        self.client.force_authenticate(self.emp_user)
        leave_id = self.apply().json()['id']
        self.client.force_authenticate(self.hr)
        res = self.client.post(f'{BASE}leave-requests/{leave_id}/approve/')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(LeaveRequest.objects.get(pk=leave_id).status, 'pending')

    def test_employee_cannot_approve(self):
        self.balance(self.e1, credited=12)
        self.client.force_authenticate(self.emp_user)
        leave_id = self.apply().json()['id']
        self.assertEqual(self.client.post(f'{BASE}leave-requests/{leave_id}/approve/').status_code, 403)

    def test_request_cannot_span_two_months(self):
        self.client.force_authenticate(self.emp_user)
        self.assertEqual(self.apply('2026-12-30', '2027-01-02', '4').status_code, 400)

    def test_employee_sees_only_own_requests(self):
        mine = LeaveRequest.objects.create(company=self.company, employee=self.e1, leave_type=self.cl,
                                           from_date=date(2026, 12, 1), to_date=date(2026, 12, 1), days=1)
        LeaveRequest.objects.create(company=self.company, employee=self.e2, leave_type=self.cl,
                                    from_date=date(2026, 12, 2), to_date=date(2026, 12, 2), days=1)
        self.client.force_authenticate(self.emp_user)
        self.assertEqual([r['id'] for r in self.client.get(BASE + 'leave-requests/').json()], [mine.id])

    def test_unpaid_leave_feeds_suggested_lop(self):
        LeaveRequest.objects.create(company=self.company, employee=self.e1, leave_type=self.lwp,
                                    from_date=date(2026, 12, 7), to_date=date(2026, 12, 9), days=3,
                                    status='approved')
        MonthlyAttendance.objects.create(company=self.company, employee=self.e1, month=date(2026, 12, 1))
        self.client.force_authenticate(self.hr)
        row = self.client.get(BASE + 'monthly/?month=2026-12-01').json()[0]
        self.assertEqual(Decimal(row['suggested_lop_days']), Decimal('3'))

    def test_bulk_upload_is_all_or_nothing_and_lock_works(self):
        self.client.force_authenticate(self.hr)
        ok = self.client.post(BASE + 'monthly/bulk/', {'month': '2026-12-01', 'rows': [
            {'employee_code': 'E1', 'lop_days': 2, 'overtime_hours': 5},
            {'employee_code': 'E2', 'lop_days': 0}]}, format='json')
        self.assertEqual(ok.json(), {'saved': 2})
        record = MonthlyAttendance.objects.get(employee=self.e1)
        self.assertEqual((record.month_days, record.paid_days), (31, Decimal('29')))

        bad = self.client.post(BASE + 'monthly/bulk/', {'month': '2026-12-01', 'rows': [
            {'employee_code': 'E1', 'lop_days': 1}, {'employee_code': 'NOPE', 'lop_days': 0}]},
            format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('2', bad.json()['errors'])
        record.refresh_from_db()
        self.assertEqual(record.lop_days, Decimal('2'))  # nothing was saved

        self.client.post(BASE + 'monthly/lock/', {'month': '2026-12-01'}, format='json')
        again = self.client.post(BASE + 'monthly/bulk/', {'month': '2026-12-01', 'rows': [
            {'employee_code': 'E1', 'lop_days': 1}]}, format='json')
        self.assertEqual(again.status_code, 400)
        patch = self.client.patch(f'{BASE}monthly/{record.id}/', {'lop_days': '1'}, format='json')
        self.assertEqual(patch.status_code, 400)