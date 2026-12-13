"""Test URLconf: the production URLconf plus the studio routes, which in
production exist only when the flag is on at start-up (see vorneq_app)."""
from django.conf.urls.i18n import i18n_patterns
from django.urls import include, path

from config.urls import urlpatterns as base_patterns

urlpatterns = list(base_patterns) + i18n_patterns(
    path("music/", include("apps.music_studio.urls")),
    prefix_default_language=True,
)
