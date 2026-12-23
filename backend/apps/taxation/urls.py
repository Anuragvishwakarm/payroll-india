from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (AdjustmentViewSet, ComputationViewSet, DeclarationViewSet, DeductionCategoryView,
                    OpeningBalanceViewSet, RegimeChoiceViewSet)

router = DefaultRouter()
router.register('declarations', DeclarationViewSet, basename='tax-declaration')
router.register('openings', OpeningBalanceViewSet, basename='tax-opening')
router.register('adjustments', AdjustmentViewSet, basename='tax-adjustment')
router.register('regime-choices', RegimeChoiceViewSet, basename='tax-regime-choice')
router.register('computations', ComputationViewSet, basename='tax-computation')

urlpatterns = [path('deduction-categories/', DeductionCategoryView.as_view())] + router.urls