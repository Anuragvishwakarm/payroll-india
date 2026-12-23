from rest_framework.routers import DefaultRouter

from .views import SettlementItemViewSet, SettlementViewSet

router = DefaultRouter()
router.register('items', SettlementItemViewSet, basename='settlement-item')
router.register('records', SettlementViewSet, basename='settlement')

urlpatterns = router.urls