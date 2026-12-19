from django.conf import settings
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from django.contrib import admin
from django.urls import include, path
from .views import health


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("users.urls")),
    path("api/scout/", include("scout.urls")),
    path("api/", include("basecamps.urls")),
    path("api/", include("loadouts.urls")),
    path("api/", include("pins.urls")),
    path("api/health/", health, name="health"),

]

if settings.DEBUG:  # interactive docs are a development tool; production serves only the committed file
    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    ]
