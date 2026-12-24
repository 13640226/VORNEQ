"""PRIVACY-01: registration is a deliberate decision per environment."""
from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings


class AccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        # Existing accounts are unaffected; social sign-up asks the same question.
        return settings.VORNEQ_SIGNUP_OPEN
