"""Explicit test-only gate, distinct from product release and financial authority."""
import os
from uuid import UUID

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import Http404

from apps.platform_shell.capabilities.actor import BoundActor

LAB_URLCONF = "config.tests.financial_research_lab_urls"


def configured_identity():
    if (getattr(settings, "ROOT_URLCONF", None) != LAB_URLCONF
            or getattr(settings, "VORNEQ_ENV", None) != "development"
            or getattr(settings, "VORNEQ_FINANCIAL_RESEARCH_LAB_ENABLED", False) is not True
            or any(key in os.environ for key in ("RENDER", "RENDER_SERVICE_ID",
                                                 "VORNEQ_AI_LEDGER_DATABASE_URL"))):
        raise Http404()
    raw = getattr(settings, "VORNEQ_FINANCIAL_RESEARCH_LAB_IDENTITY_ID", None)
    if type(raw) is not str:
        raise Http404()
    try:
        value = UUID(raw)
    except ValueError:
        raise Http404() from None
    if str(value) != raw:
        raise Http404()
    return value


def authorized_actor(request):
    expected = configured_identity()
    try:
        actor = BoundActor.from_request(request)
        identity = actor.revalidate()
    except PermissionDenied:
        raise Http404() from None
    if actor.identity_id != expected or identity.pk != expected:
        raise Http404()
    return actor
