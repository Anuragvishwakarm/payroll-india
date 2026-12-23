from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (('Payroll', {'fields': ('company', 'role')}),)
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (('Payroll', {'fields': ('company', 'role')}),)
    list_display = ('username', 'role', 'company', 'is_active')
    list_filter = ('role', 'company', 'is_active')