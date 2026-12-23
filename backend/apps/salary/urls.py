from rest_framework.routers import DefaultRouter

from .views import (EmployeeSalaryViewSet, SalaryComponentViewSet, SalaryStructureViewSet,
                    StructureLineViewSet)

router = DefaultRouter()
router.register('components', SalaryComponentViewSet, basename='component')
router.register('structures', SalaryStructureViewSet, basename='structure')
router.register('structure-lines', StructureLineViewSet, basename='structure-line')
router.register('employee-salaries', EmployeeSalaryViewSet, basename='employee-salary')

urlpatterns = router.urls