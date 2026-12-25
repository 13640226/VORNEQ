"""SEC-02: one client address for allauth rate limits and the axes lockout.

Both follow ALLAUTH_TRUSTED_CLIENT_IP_HEADER / ALLAUTH_TRUSTED_PROXY_COUNT. With
neither set nothing is trusted and the address is REMOTE_ADDR, as before.
"""
from allauth.account.adapter import get_adapter
from django.core.exceptions import ImproperlyConfigured, PermissionDenied


def axes_client_ip(request):
    try:
        return get_adapter(request).get_client_ip(request)
    except (ImproperlyConfigured, PermissionDenied):
        # The trusted header is missing or malformed. Failures must still be
        # counted, so use the connection address, never an unchecked header.
        return request.META.get("REMOTE_ADDR")
