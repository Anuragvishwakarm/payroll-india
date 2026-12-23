from django.urls import path
from rest_framework.routers import DefaultRouter

from . import self_service as me

router = DefaultRouter()
router.register('declarations', me.MyDeclarationViewSet, basename='me-declaration')

urlpatterns = [
    path('regime/', me.MyRegimeView.as_view()),
    path('tax-summary/', me.MyTaxSummaryView.as_view()),
    path('deduction-categories/', me.DeductionCategoriesView.as_view()),
] + router.urls