from django.urls import path

from .views import ConditionsView, DiscoverView, InspectView, LandCheckView, LocateView

urlpatterns = [
    path("land-check/", LandCheckView.as_view(), name="scout-land-check"),
    path("locate/", LocateView.as_view(), name="scout-locate"),
    path("conditions/", ConditionsView.as_view(), name="scout-conditions"),
    path("discover/", DiscoverView.as_view(), name="scout-discover"),
    path("inspect/", InspectView.as_view(), name="scout-inspect"),
]
