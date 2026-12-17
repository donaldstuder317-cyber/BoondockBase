from django.urls import path

from .views import BasecampItemListCreateView, LoadoutItemDetailView

urlpatterns = [
    path("basecamps/<int:basecamp_id>/items/", BasecampItemListCreateView.as_view(), name="basecamp-items"),
    path("items/<int:pk>/", LoadoutItemDetailView.as_view(), name="item-detail"),
]
