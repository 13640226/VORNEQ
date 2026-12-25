from django.urls import path

from .views import account_delete, profile_avatar, profile_edit


urlpatterns = [
    path("profile/edit/", profile_edit, name="profile_edit"),
    path("profile/delete/", account_delete, name="account_delete"),
    path("profile/avatar/", profile_avatar, name="profile_avatar"),
]
