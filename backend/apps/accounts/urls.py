from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import LoginView, MeView
from .password_reset import ResetConfirmView, ResetRequestView
from .self_service import ChangePasswordKeepSessionView
from .session_control import EndOtherSessionsView, SessionRefreshView

urlpatterns = [
    path('login/', LoginView.as_view()),
    path('refresh/', SessionRefreshView.as_view()),
    path('me/', MeView.as_view()),
    path('change-password/', ChangePasswordKeepSessionView.as_view()),
    path('sessions/end-others/', EndOtherSessionsView.as_view()),
    path('password-reset/request/', ResetRequestView.as_view()),
    path('password-reset/confirm/', ResetConfirmView.as_view()),
]
