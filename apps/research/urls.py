from django.urls import path

from . import views

app_name = "research"

urlpatterns = [
    path("", views.project_list, name="list"),
    path("new/", views.project_create, name="create"),
    path("trash/", views.trash, name="trash"),
    path("<uuid:project_id>/", views.project_detail, name="project"),
    path("<uuid:project_id>/edit/", views.project_edit, name="edit"),
    path("<uuid:project_id>/add/", views.item_add, name="add"),
    path("<uuid:project_id>/export/", views.project_export, name="export"),
    path("<uuid:project_id>/delete/", views.project_delete, name="delete"),
    path("<uuid:project_id>/erase/", views.project_erase, name="erase"),
    path("<uuid:project_id>/restore/", views.project_restore, name="restore"),
    path("<uuid:project_id>/items/<uuid:item_id>/", views.item_comment, name="comment"),
    path("<uuid:project_id>/items/<uuid:item_id>/remove/", views.item_remove, name="remove"),
]
