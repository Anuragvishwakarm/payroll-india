from rest_framework.routers import DefaultRouter

from .adjustment_views import AdjustmentViewSet
from .arrears_views import ArrearsViewSet
from .bonus_views import BonusRunViewSet
from .loan_views import LoanViewSet
from .lwf_views import LWFRuleViewSet
from .views import PayrollRunViewSet, PayslipViewSet

router = DefaultRouter()
router.register('runs', PayrollRunViewSet, basename='payroll-run')
router.register('payslips', PayslipViewSet, basename='payslip')
router.register('adjustments', AdjustmentViewSet, basename='payroll-adjustment')
router.register('loans', LoanViewSet, basename='payroll-loan')
router.register('bonus', BonusRunViewSet, basename='payroll-bonus')
router.register('lwf-rules', LWFRuleViewSet, basename='payroll-lwf-rule')
router.register('arrears', ArrearsViewSet, basename='payroll-arrears')

urlpatterns = router.urls