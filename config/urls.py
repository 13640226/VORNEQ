"""
URL configuration for VORNEQ.
"""

from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.staticfiles.storage import staticfiles_storage
from django.http import HttpResponseRedirect
from django.urls import include, path, re_path
from django.views.generic import RedirectView, TemplateView

from apps.platform_shell.diagnostics import diagnostics_urlpatterns
from apps.platform_shell.registry import registry as platform_registry
from apps.memory.page import memory_page
from config.article_views import article_detail, legal_page
from config.account_views import AccountEmailView
from config.health import health_check, liveness
from config.language_views import set_language
from config.inspect_views import context_view, inspect_entry
from config.metrics import metrics_view
from config.public_graph_views import public_graph_presentation_view, public_graph_view
from config.views import (
    discover,
    knowledge,
    home,
    orientation,
    profile,
    robots_txt,
    search_page,
    search_public_sources,
    shell_test_view,
    sitemap_xml,
)


def favicon_redirect(request):
    return HttpResponseRedirect(staticfiles_storage.url("favicon.svg"))


# Non-localized operational and API endpoints.
urlpatterns = [
    path("health/", health_check, name="health"),
    path("health/live/", liveness, name="health-live"),
    path("health/ready/", health_check, name="health-ready"),
    path("favicon.ico", favicon_redirect, name="favicon"),
    path("robots.txt", robots_txt, name="robots_txt"),
    path("sitemap.xml", sitemap_xml, name="sitemap_xml"),
    path("metrics", metrics_view, name="prometheus-django-metrics"),
    path("", include("django_prometheus.urls")),
    path("i18n/setlang/", set_language, name="set_language"),
    path("api/", include("apps.core.urls")),
    path("api/verification/", include("apps.verification.urls")),
    path("api/media/", include("apps.media.urls")),
    path("api/search/", include("apps.search.urls")),
    path("api/ai/v1/", include("apps.ai_core.urls")),
    path("api/memory/v1/", include("apps.memory.urls")),
    path("artifacts/<uuid:artifact_id>/graph/", public_graph_view, name="public_graph"),
    # CAP-ACTOR-02: empty list unless staging + flag + diagnostic Identity id.
    *diagnostics_urlpatterns(),
]


urlpatterns += i18n_patterns(
    path("admin/", admin.site.urls),
    path("", home, name="home"),
    path("discover/", discover, name="discover"),
    re_path(r"^(?P<key>impressum|datenschutz)/$", legal_page, name="legal_page"),
    path("articles/<slug:slug>/", article_detail, name="article_detail"),
    path("orientation/", orientation, name="orientation"),
    path("platform-report/", TemplateView.as_view(template_name="reports/platform_review.html"), name="platform_report"),
    path("knowledge/", knowledge, name="knowledge"),
    path("discover/knowledge/", knowledge, name="discover_knowledge"),
    path("discover/media/", discover, {"domain": "media"}, name="discover_media"),
    path(
        "discover/software-services/",
        discover,
        {"domain": "software-services"},
        name="discover_software_services",
    ),
    path(
        "discover/products-commerce/",
        discover,
        {"domain": "products-commerce"},
        name="discover_products_commerce",
    ),
    path("search/", search_page, name="search_page"),
    path("search/public/", search_public_sources, name="search_public_sources"),
    path("inspect/", inspect_entry, name="inspect_entry"),
    path("context/<uuid:artifact_id>/", context_view, name="context_view"),
    path(
        "evidence/<uuid:artifact_id>/graph/",
        public_graph_presentation_view,
        name="public_graph_presentation",
    ),
    path("profile/", profile, name="profile"),
    path("memory/", memory_page, name="memory_page"),
    path("shell-test/", shell_test_view, name="shell_test"),
    path("", include("apps.profiles.urls")),
    path("accounts/email/", AccountEmailView.as_view(), name="account_email"),
    path("accounts/", include("allauth.urls")),
    path("apps/", include("apps.platform_shell.urls")),
    path(
        "library/",
        RedirectView.as_view(
            pattern_name="marketplace:index",
            permanent=True,
            query_string=True,
        ),
        name="legacy_library_index",
    ),
    # Keep legacy detail/reader routes alive until Marketplace has explicit
    # equivalents, so purchased content and historical links do not break.
    path("library/", include("library.urls")),
    path("graph/", include("apps.graph.urls")),
    *platform_registry.localized_urlpatterns(),
    prefix_default_language=True,
)


if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
