from django.urls import path

from .views import ApplyPresetView, BasecampItemListCreateView, LoadoutItemDetailView, PresetListView

urlpatterns = [
    path("basecamps/<int:basecamp_id>/items/", BasecampItemListCreateView.as_view(), name="basecamp-items"),
    path("items/<int:pk>/", LoadoutItemDetailView.as_view(), name="item-detail"),
    path("basecamps/<int:basecamp_id>/items/apply-preset/", ApplyPresetView.as_view(), name="apply-preset"),
    path("loadout-presets/", PresetListView.as_view(), name="loadout-presets"),
]
