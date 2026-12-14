from django.urls import path

from . import views, audio_views

app_name = "music_studio"

urlpatterns = [
    path("", views.project_list, name="list"),
    path("projects/<uuid:project_id>/", views.project_detail, name="project"),
    path("projects/<uuid:project_id>/audio/", audio_views.audio_list, name="audio_list"),
    path("projects/<uuid:project_id>/audio/upload/", audio_views.audio_upload, name="audio_upload"),
    path("audio/<uuid:asset_id>/play/", audio_views.audio_play, name="audio_play"),
    path("audio/<uuid:asset_id>/download/", audio_views.audio_download, name="audio_download"),
    path("audio/<uuid:asset_id>/delete/", audio_views.audio_delete, name="audio_delete"),
    path("projects/<uuid:project_id>/rename/", views.project_rename, name="rename"),
    path("projects/<uuid:project_id>/compose/", views.project_compose, name="compose"),
    path("projects/<uuid:project_id>/delete/", views.project_delete, name="delete"),
    path("versions/<uuid:version_id>/", views.version_detail, name="version"),
    path("versions/<uuid:version_id>/playback/", views.version_playback, name="playback"),
    path("versions/<uuid:version_id>/export/<slug:kind>/", views.version_export, name="export"),
    path("versions/<uuid:version_id>/download/<slug:kind>/", views.version_download, name="download"),
]
