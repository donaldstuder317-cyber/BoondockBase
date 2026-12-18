from rest_framework.routers import SimpleRouter

from .views import PinViewSet

router = SimpleRouter()
router.register("pins", PinViewSet, basename="pin")

urlpatterns = router.urls
