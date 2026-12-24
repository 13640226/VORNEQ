from django import template
from django.urls import reverse
from django.utils.translation import gettext

from apps.content.legal import published_legal_keys

register = template.Library()


@register.simple_tag
def legal_links():
    """Links to the published legal texts; empty until an editor publishes them."""
    names = {"impressum": gettext("Legal notice"), "datenschutz": gettext("Privacy policy")}
    return [{"key": key, "name": names[key], "url": reverse("legal_page", args=[key])}
            for key in published_legal_keys()]
