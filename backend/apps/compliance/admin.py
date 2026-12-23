from django.contrib import admin

from .models import (ESIRule, IncomeTaxRegimeRule, IncomeTaxSlab, LabourCodeRule,
                     PFRule, ProfessionalTaxSlab)

for model in (PFRule, ESIRule, LabourCodeRule, IncomeTaxRegimeRule):
    admin.site.register(model, type(f'{model.__name__}Admin', (admin.ModelAdmin,),
                                    {'list_display': ('__str__', 'effective_from', 'effective_to')}))


@admin.register(ProfessionalTaxSlab)
class ProfessionalTaxSlabAdmin(admin.ModelAdmin):
    list_display = ('state', 'gender', 'above', 'up_to', 'monthly_amount', 'february_amount', 'effective_from')
    list_filter = ('state', 'gender')


@admin.register(IncomeTaxSlab)
class IncomeTaxSlabAdmin(admin.ModelAdmin):
    list_display = ('regime', 'above', 'up_to', 'rate', 'effective_from')
    list_filter = ('regime',)