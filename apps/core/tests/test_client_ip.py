"""SEC-02: the lockout must follow the visitor, not the proxy in front of the app."""
from axes.helpers import get_client_ip_address
from axes.models import AccessAttempt
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

PROXY = "10.0.0.5"
HEADER = {"ALLAUTH_TRUSTED_CLIENT_IP_HEADER": "CF-Connecting-IP"}


def address(**meta):
    return get_client_ip_address(RequestFactory().post("/", REMOTE_ADDR=PROXY, **meta))


class ClientAddressTests(TestCase):
    def test_nothing_is_trusted_by_default(self):
        self.assertEqual(address(HTTP_X_FORWARDED_FOR="203.0.113.9", HTTP_CF_CONNECTING_IP="203.0.113.9"), PROXY)

    @override_settings(**HEADER)
    def test_trusted_header_wins_over_a_made_up_forwarded_for(self):
        self.assertEqual(
            address(HTTP_CF_CONNECTING_IP="203.0.113.9", HTTP_X_FORWARDED_FOR="198.51.100.1"), "203.0.113.9")

    @override_settings(**HEADER)
    def test_missing_or_malformed_header_falls_back_to_the_connection(self):
        self.assertEqual(address(), PROXY)
        self.assertEqual(address(HTTP_CF_CONNECTING_IP="not-an-address"), PROXY)

    @override_settings(ALLAUTH_TRUSTED_PROXY_COUNT=2)
    def test_proxy_count_reads_from_the_right(self):
        self.assertEqual(address(HTTP_X_FORWARDED_FOR="1.2.3.4, 203.0.113.9, 10.0.0.1"), "203.0.113.9")
        self.assertEqual(address(HTTP_X_FORWARDED_FOR="1.2.3.4"), PROXY)


@override_settings(ACCOUNT_RATE_LIMITS=False)
class LockoutPerVisitorTests(TestCase):
    """Rate limits are off so that only the axes lockout decides."""

    def setUp(self):
        cache.clear()
        get_user_model().objects.create_user("lockout-user", password="right-Pass-123")

    def sign_in(self, visitor, password):
        return self.client.post(
            reverse("account_login"), {"login": "lockout-user", "password": password},
            REMOTE_ADDR=PROXY, HTTP_CF_CONNECTING_IP=visitor)

    @override_settings(**HEADER)
    def test_a_stranger_cannot_lock_out_the_owner(self):
        for _ in range(6):
            self.sign_in("198.51.100.1", "wrong")
        self.assertEqual(set(AccessAttempt.objects.values_list("ip_address", flat=True)), {"198.51.100.1"})
        self.sign_in("198.51.100.1", "right-Pass-123")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.sign_in("203.0.113.9", "right-Pass-123")
        self.assertIn("_auth_user_id", self.client.session)

    def test_without_the_setting_all_visitors_share_the_lockout(self):
        """Documents why the setting is needed behind a proxy."""
        for _ in range(6):
            self.sign_in("198.51.100.1", "wrong")
        self.sign_in("203.0.113.9", "right-Pass-123")
        self.assertNotIn("_auth_user_id", self.client.session)
