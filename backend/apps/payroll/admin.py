from django.contrib import admin

from .models import PayrollRun, Payslip, PayslipLine


class PayslipLineInline(admin.TabularInline):
    model = PayslipLine
    extra = 0
    readonly_fields = ('kind', 'code', 'name', 'amount', 'note', 'order', 'company')


@admin.register(PayrollRun)
class PayrollRunAdmin(admin.ModelAdmin):
    list_display = ('company', 'month', 'status', 'calculated_at')
    list_filter = ('company', 'status')


@admin.register(Payslip)
class PayslipAdmin(admin.ModelAdmin):
    list_display = ('employee', 'run', 'gross_earnings', 'total_deductions', 'net_pay')
    inlines = [PayslipLineInline]