from django.contrib import admin

from .models import Branch, Company


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ('name', 'legal_name', 'state', 'is_active')
    search_fields = ('name', 'legal_name', 'pan')


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = ('name', 'company', 'state', 'is_active')
    list_filter = ('company', 'state')