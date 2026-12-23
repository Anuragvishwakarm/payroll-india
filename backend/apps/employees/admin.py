from django.contrib import admin

from .models import Department, Designation, Employee

admin.site.register(Department)
admin.site.register(Designation)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ('employee_code', 'full_name', 'company', 'branch', 'status')
    list_filter = ('company', 'status')
    search_fields = ('employee_code', 'first_name', 'last_name')