from django.urls import path

from .views import LandCheckView, LocateView

urlpatterns = [
    path("land-check/", LandCheckView.as_view(), name="scout-land-check"),
    path("locate/", LocateView.as_view(), name="scout-locate"),
]
