from django.contrib import admin

from .models import Holiday, LeaveBalance, LeaveRequest, LeaveType, MonthlyAttendance

admin.site.register(LeaveType)
admin.site.register(LeaveBalance)
admin.site.register(LeaveRequest)
admin.site.register(Holiday)


@admin.register(MonthlyAttendance)
class MonthlyAttendanceAdmin(admin.ModelAdmin):
    list_display = ('employee', 'month', 'lop_days', 'overtime_hours', 'is_locked')
    list_filter = ('company', 'month', 'is_locked')