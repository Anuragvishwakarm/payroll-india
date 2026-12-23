from django.contrib import admin

from .models import EmployeeSalary, SalaryComponent, SalaryStructure, StructureLine

admin.site.register(SalaryComponent)
admin.site.register(SalaryStructure)
admin.site.register(StructureLine)
admin.site.register(EmployeeSalary)