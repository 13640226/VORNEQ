from django.urls import path

from . import views

app_name = "memory"

urlpatterns = [
    path("memories/", views.memories_view, name="memories"),
    path("memories/search/", views.memory_search_view, name="search"),
    path("memories/export/", views.memory_export_view, name="export"),
    path("memories/delete-all/", views.delete_all_view, name="delete-all"),
    path("memories/<uuid:memory_id>/", views.memory_detail_view, name="detail"),
    path("memories/<uuid:memory_id>/restore/", views.memory_restore_view, name="restore"),
    path("consent/", views.consent_view, name="consent"),
]
