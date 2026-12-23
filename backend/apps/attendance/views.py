from django.utils.dateparse import parse_date
from rest_framework import mixins
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet, ModelViewSet, ReadOnlyModelViewSet

from apps.accounts.models import User
from apps.core import notify
from apps.core.mixins import TenantQuerysetMixin
from apps.core.permissions import CanManage, HasCompany
from apps.employees.models import Employee

from . import services
from .models import Holiday, LeaveBalance, LeaveRequest, LeaveType, MonthlyAttendance
from .serializers import (BulkAttendanceSerializer, GrantLeaveSerializer, LeaveBalanceSerializer,
                          LeaveRequestSerializer, LeaveTypeSerializer, MonthSerializer,
                          HolidaySerializer, MonthlyAttendanceSerializer)

MANAGER_ROLES = (User.Role.COMPANY_ADMIN, User.Role.HR)


def is_manager(user):
    return user.role in MANAGER_ROLES


class OwnRecordsMixin:
    """Plain employees only ever see their own records."""

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.user.role == User.Role.EMPLOYEE:
            qs = qs.filter(employee__user=self.request.user)
        return qs


class LeaveTypeViewSet(TenantQuerysetMixin, ModelViewSet):
    queryset = LeaveType.objects.all()
    serializer_class = LeaveTypeSerializer
    permission_classes = [IsAuthenticated, HasCompany, CanManage]


class LeaveBalanceViewSet(TenantQuerysetMixin, OwnRecordsMixin, ReadOnlyModelViewSet):
    queryset = LeaveBalance.objects.select_related('leave_type')
    serializer_class = LeaveBalanceSerializer
    permission_classes = [IsAuthenticated, HasCompany, CanManage]

    @action(detail=False, methods=['post'])
    def grant(self, request):
        """Create balances for a leave year for every active employee."""
        data = GrantLeaveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        created = services.grant_leave_year(request.user.company, data.validated_data['leave_year'])
        return Response({'created': created})


class LeaveRequestViewSet(TenantQuerysetMixin, OwnRecordsMixin, mixins.CreateModelMixin,
                          mixins.ListModelMixin, mixins.RetrieveModelMixin, GenericViewSet):
    queryset = LeaveRequest.objects.select_related('employee', 'leave_type')
    serializer_class = LeaveRequestSerializer
    permission_classes = [IsAuthenticated, HasCompany]

    def _run(self, func, request, pk, **kwargs):
        self.get_object()  # tenant and ownership check
        try:
            leave = func(pk, request.user, **kwargs)
        except services.LeaveError as exc:
            raise ValidationError(str(exc))
        return Response(self.get_serializer(leave).data)

    @action(detail=False, methods=['get'], url_path='working-days')
    def working_days(self, request):
        """How many days of a date range count as leave: weekly offs and holidays are skipped."""
        start = parse_date(request.query_params.get('from_date', ''))
        end = parse_date(request.query_params.get('to_date', ''))
        if not start or not end or end < start or (end - start).days > 31:
            raise ValidationError('Give from_date and to_date (YYYY-MM-DD), at most 31 days apart.')
        user = request.user
        if user.role == User.Role.EMPLOYEE:
            employee = getattr(user, 'employee_profile', None)
        else:
            raw = request.query_params.get('employee', '')
            employee = (Employee.objects.select_related('branch')
                        .filter(company=user.company, pk=int(raw)).first()) if raw.isdigit() else None
        if employee is None:
            raise ValidationError('Employee not found.')
        return Response({'working_days': len(services.working_dates(employee, start, end)),
                         'calendar_days': (end - start).days + 1})

    def _require_manager(self, request):
        if not is_manager(request.user):
            raise PermissionDenied('Only company admin or HR can do this.')

    @action(detail=True, methods=['post'])
    def approve(self, request, pk=None):
        self._require_manager(request)
        response = self._run(services.approve_leave, request, pk, note=request.data.get('note', ''))
        notify.leave_decided(self.get_object(), True, request.data.get('note', ''))
        return response

    @action(detail=True, methods=['post'])
    def reject(self, request, pk=None):
        self._require_manager(request)
        response = self._run(services.reject_leave, request, pk, note=request.data.get('note', ''))
        notify.leave_decided(self.get_object(), False, request.data.get('note', ''))
        return response

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        return self._run(services.cancel_leave, request, pk, is_manager=is_manager(request.user),
                         note=request.data.get('note', ''))


class MonthlyAttendanceViewSet(TenantQuerysetMixin, OwnRecordsMixin, mixins.CreateModelMixin,
                               mixins.ListModelMixin, mixins.RetrieveModelMixin,
                               mixins.UpdateModelMixin, GenericViewSet):
    queryset = MonthlyAttendance.objects.select_related('employee')
    serializer_class = MonthlyAttendanceSerializer
    permission_classes = [IsAuthenticated, HasCompany, CanManage]

    def get_queryset(self):
        qs = super().get_queryset()
        month = self.request.query_params.get('month')
        if month:
            parsed = parse_date(month)
            if not parsed:
                raise ValidationError({'month': 'Use YYYY-MM-DD.'})
            qs = qs.filter(month=parsed)
        employee = self.request.query_params.get('employee')
        return qs.filter(employee_id=employee) if employee else qs

    @action(detail=False, methods=['post'])
    def bulk(self, request):
        """Upload a whole month: {"month": "2026-12-01", "rows": [{"employee_code": "E1", "lop_days": 2}]}"""
        data = BulkAttendanceSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            saved = services.bulk_upsert_attendance(
                request.user.company, data.validated_data['month'], data.validated_data['rows'])
        except services.BulkValidationError as exc:
            return Response({'errors': exc.errors}, status=400)
        return Response({'saved': saved})

    def _set_lock(self, request, locked):
        data = MonthSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        month = data.validated_data['month']
        if not locked:
            from apps.payroll.models import PayrollRun
            if PayrollRun.objects.filter(company=request.user.company, month=month,
                                         status=PayrollRun.Status.LOCKED).exists():
                raise ValidationError('Payroll for this month is locked, so attendance cannot be unlocked.')
        count = MonthlyAttendance.objects.filter(company=request.user.company, month=month).update(is_locked=locked)
        return Response({'locked' if locked else 'unlocked': count})

    @action(detail=False, methods=['post'])
    def lock(self, request):
        return self._set_lock(request, True)

    @action(detail=False, methods=['post'])
    def unlock(self, request):
        return self._set_lock(request, False)


class HolidayViewSet(TenantQuerysetMixin, ModelViewSet):
    """Company-wide holidays, plus holidays of a single branch. Everyone reads; admin and HR write."""
    queryset = Holiday.objects.select_related('branch')
    serializer_class = HolidaySerializer
    permission_classes = [IsAuthenticated, HasCompany, CanManage]

    def get_queryset(self):
        qs = super().get_queryset()
        year = self.request.query_params.get('year', '')
        return qs.filter(date__year=int(year)) if year.isdigit() else qs
