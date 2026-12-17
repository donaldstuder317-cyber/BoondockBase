from rest_framework.routers import SimpleRouter

from .views import BasecampViewSet

router = SimpleRouter()
router.register("basecamps", BasecampViewSet, basename="basecamp")

urlpatterns = router.urls
