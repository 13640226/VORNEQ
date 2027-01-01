"""The production URLconf plus the routes that exist only with the flag on at start-up."""
from django.conf.urls.i18n import i18n_patterns
from django.urls import include, path

from config.urls import urlpatterns as base_patterns

urlpatterns = list(base_patterns) + i18n_patterns(
    path("research/", include("apps.research.urls")), prefix_default_language=True)
