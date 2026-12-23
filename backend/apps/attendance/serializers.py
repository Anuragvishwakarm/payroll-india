import calendar
from decimal import Decimal

from django.db.models import Q
from rest_framework import serializers

from apps.accounts.models import User
from apps.core.serializers import TenantSerializer
from apps.employees.models import Employee

from .models import Holiday, LeaveBalance, LeaveRequest, LeaveType, MonthlyAttendance
from .services import suggested_lop_days, working_dates


class LeaveTypeSerializer(TenantSerializer):
    class Meta:
        model = LeaveType
        fields = ['id', 'company', 'code', 'name', 'is_paid', 'annual_quota',
                  'carry_forward_limit', 'is_active', 'is_encashable']


class LeaveBalanceSerializer(serializers.ModelSerializer):
    available = serializers.DecimalField(max_digits=6, decimal_places=1, read_only=True)

    class Meta:
        model = LeaveBalance
        fields = ['id', 'employee', 'leave_type', 'leave_year', 'opening', 'credited', 'used', 'available']


class GrantLeaveSerializer(serializers.Serializer):
    leave_year = serializers.IntegerField(min_value=2000, max_value=2100)


class LeaveRequestSerializer(TenantSerializer):
    employee = serializers.PrimaryKeyRelatedField(queryset=Employee.objects.all(), required=False)

    class Meta:
        model = LeaveRequest
        fields = ['id', 'company', 'employee', 'leave_type', 'from_date', 'to_date', 'days', 'reason',
                  'status', 'decided_by', 'decided_at', 'decision_note']
        read_only_fields = ['status', 'decided_by', 'decided_at', 'decision_note']
        extra_kwargs = {'days': {'required': False}}  # left out = every working day in the range

    def validate(self, attrs):
        attrs = super().validate(attrs)
        user = self.context['request'].user
        if user.role == User.Role.EMPLOYEE:
            profile = getattr(user, 'employee_profile', None)
            if profile is None:
                raise serializers.ValidationError('Your user is not linked to an employee record.')
            attrs['employee'] = profile  # employees can only apply for themselves
        elif 'employee' not in attrs:
            raise serializers.ValidationError({'employee': 'This field is required.'})

        employee, leave_type = attrs['employee'], attrs['leave_type']
        if employee.company_id != user.company_id:
            raise serializers.ValidationError({'employee': 'Employee not found in your company.'})
        if leave_type.company_id != user.company_id:
            raise serializers.ValidationError({'leave_type': 'Leave type not found in your company.'})
        start, end = attrs['from_date'], attrs['to_date']
        days = attrs.get('days')
        if end < start:
            raise serializers.ValidationError('to_date cannot be before from_date.')
        if (start.year, start.month) != (end.year, end.month):
            raise serializers.ValidationError('A request cannot span two months. Split it at the month end.')
        working = len(working_dates(employee, start, end))
        if working == 0:
            raise serializers.ValidationError('All these dates are weekly offs or holidays. Pick working days.')
        if days is None:
            days = Decimal(working)
            attrs['days'] = days
        if days <= 0 or days > working or (days * 2) % 1 != 0:
            raise serializers.ValidationError('Days must be in steps of 0.5 and fit inside the working days (weekly offs and holidays are not counted).')
        if not leave_type.is_active:
            raise serializers.ValidationError({'leave_type': 'This leave type is not active.'})
        if employee.status == Employee.Status.EXITED or start < employee.date_of_joining:
            raise serializers.ValidationError('Employee is not employed on these dates.')
        overlap = LeaveRequest.objects.filter(
            employee=employee, status__in=[LeaveRequest.Status.PENDING, LeaveRequest.Status.APPROVED],
            from_date__lte=end, to_date__gte=start)
        if overlap.exists():
            raise serializers.ValidationError('This overlaps another pending or approved request.')
        return attrs


class MonthSerializer(serializers.Serializer):
    month = serializers.DateField()

    def validate_month(self, value):
        if value.day != 1:
            raise serializers.ValidationError('Use the first day of the month, like 2026-12-01.')
        return value


class BulkAttendanceSerializer(MonthSerializer):
    rows = serializers.ListField(child=serializers.DictField(), allow_empty=False)


class MonthlyAttendanceSerializer(TenantSerializer):
    paid_days = serializers.DecimalField(max_digits=5, decimal_places=1, read_only=True)
    suggested_lop_days = serializers.SerializerMethodField()

    class Meta:
        model = MonthlyAttendance
        fields = ['id', 'company', 'employee', 'month', 'month_days', 'lop_days', 'overtime_hours',
                  'paid_days', 'suggested_lop_days', 'remarks', 'is_locked']
        read_only_fields = ['month_days', 'is_locked']

    def get_suggested_lop_days(self, obj):
        return suggested_lop_days(obj.employee, obj.month)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance and self.instance.is_locked:
            raise serializers.ValidationError('This month is locked. Unlock it first.')
        month = attrs.get('month', getattr(self.instance, 'month', None))
        if month and month.day != 1:
            raise serializers.ValidationError({'month': 'Use the first day of the month.'})
        employee = attrs.get('employee')
        if employee is not None and employee.company_id != self.context['request'].user.company_id:
            raise serializers.ValidationError({'employee': 'Employee not found in your company.'})
        lop = attrs.get('lop_days')
        if lop is not None and ((lop * 2) % 1 != 0 or lop < 0):
            raise serializers.ValidationError({'lop_days': 'Use steps of 0.5, not negative.'})
        lop_now = lop if lop is not None else getattr(self.instance, 'lop_days', None)
        if month and lop_now is not None and lop_now > calendar.monthrange(month.year, month.month)[1]:
            raise serializers.ValidationError({'lop_days': 'LOP days cannot be more than the days in the month.'})
        hours = attrs.get('overtime_hours')
        if hours is not None:
            if hours < 0:
                raise serializers.ValidationError({'overtime_hours': 'Overtime hours cannot be negative.'})
            if month and hours > 24 * calendar.monthrange(month.year, month.month)[1]:
                raise serializers.ValidationError({'overtime_hours': 'Overtime hours are more than the hours in the month.'})
        return attrs


class HolidaySerializer(TenantSerializer):
    class Meta:
        model = Holiday
        fields = ['id', 'company', 'date', 'name', 'branch']

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('This field may not be blank.')
        return value

    def validate(self, attrs):
        attrs = super().validate(attrs)
        day = attrs.get('date', getattr(self.instance, 'date', None))
        branch = attrs['branch'] if 'branch' in attrs else getattr(self.instance, 'branch', None)
        if day is not None and not 2000 <= day.year <= 2100:
            raise serializers.ValidationError({'date': 'Enter a date between the years 2000 and 2100.'})
        same = Holiday.objects.filter(company_id=self.context['request'].user.company_id, date=day)
        if self.instance:
            same = same.exclude(pk=self.instance.pk)
        if branch is None:
            if same.filter(branch__isnull=True).exists():
                raise serializers.ValidationError({'date': 'This date is already a company-wide holiday.'})
        elif same.filter(Q(branch__isnull=True) | Q(branch=branch)).exists():
            raise serializers.ValidationError({'date': 'This date is already a holiday for this branch.'})
        return attrs
