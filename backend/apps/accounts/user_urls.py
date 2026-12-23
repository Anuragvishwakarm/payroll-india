from rest_framework.routers import SimpleRouter

from .user_views import UserViewSet

router = SimpleRouter()
router.register('users', UserViewSet, basename='user')

urlpatterns = router.urls