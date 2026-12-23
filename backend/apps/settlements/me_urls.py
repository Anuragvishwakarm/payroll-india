from django.urls import path

from . import self_service as me

urlpatterns = [
    path('settlement/', me.MySettlementView.as_view()),
    path('settlement/statement-pdf/', me.MySettlementStatementView.as_view()),
]