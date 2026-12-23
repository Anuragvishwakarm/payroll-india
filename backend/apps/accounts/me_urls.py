from django.urls import path

from .self_service import ChangePasswordView

urlpatterns = [
    path('password/', ChangePasswordView.as_view()),
]