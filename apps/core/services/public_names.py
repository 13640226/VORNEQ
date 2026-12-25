"""Names shown to everybody. A user name signs people in and can be an e-mail
address, so it never appears on a public page (SEC-01)."""
from django.utils.translation import gettext


def public_name(first_name="", last_name=""):
    """The name chosen in the profile, else a neutral label; never an address."""
    name = f"{first_name} {last_name}".strip()
    return name if name and "@" not in name else gettext("VORNEQ member")


def public_user_name(user):
    return public_name(user.first_name, user.last_name)


def public_identity_name(identity):
    """An identity created for an account without a name was labelled with the user name."""
    binding = getattr(identity, "user_binding", None)
    user = binding.user if binding else None
    if user is not None and identity.display_name in (user.get_username(), user.email, f"user:{user.pk}"):
        return public_user_name(user)
    return identity.display_name if "@" not in identity.display_name else gettext("VORNEQ member")
