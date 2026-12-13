"""Explicit test-only URLconf. Never included by config.urls."""
from django.conf.urls.i18n import i18n_patterns
from django.urls import include, path

from config.urls import urlpatterns as product_patterns
from apps.financial_research.lab_views import dashboard

lab_patterns = ([path("", dashboard, name="dashboard")], "financial_research")
urlpatterns = [*product_patterns, *i18n_patterns(
    path("financial-research/", include(lab_patterns)), prefix_default_language=True
)]
