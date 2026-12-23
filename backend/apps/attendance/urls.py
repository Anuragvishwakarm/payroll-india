from rest_framework.routers import DefaultRouter

from .views import (HolidayViewSet, LeaveBalanceViewSet, LeaveRequestViewSet, LeaveTypeViewSet,
                    MonthlyAttendanceViewSet)

router = DefaultRouter()
router.register('leave-types', LeaveTypeViewSet, basename='leave-type')
router.register('leave-balances', LeaveBalanceViewSet, basename='leave-balance')
router.register('leave-requests', LeaveRequestViewSet, basename='leave-request')
router.register('monthly', MonthlyAttendanceViewSet, basename='monthly-attendance')
router.register('holidays', HolidayViewSet, basename='holiday')

urlpatterns = router.urls