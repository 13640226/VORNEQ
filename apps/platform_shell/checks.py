"""Django system checks for the platform registry and presentation declarations (V11.1F-B1).

Missing routes stay fail-closed at runtime (no destination); these checks make
them visible at start-up instead of being silently dropped.
"""

from collections import defaultdict

from django.core.checks import Error, Tags, Warning, register
from django.urls import NoReverseMatch, reverse
from django.utils import translation


def platform_checks(registry=None, declarations=None, languages=("fa", "de", "en")):
    from apps.platform_shell.presentation.declarations import presentation_declarations
    from apps.platform_shell.registry import registry as platform_registry

    registry = registry or platform_registry
    declarations = declarations or presentation_declarations
    messages = []
    orders = defaultdict(list)
    for manifest in registry.all():
        orders[manifest.order].append(manifest.slug)
        for lang in languages:
            with translation.override(lang):
                try:
                    reverse(manifest.url_name)
                except NoReverseMatch:
                    messages.append(Error(
                        f"App '{manifest.slug}' url_name '{manifest.url_name}' does not resolve ({lang}).",
                        hint="Navigation hides the app (fail closed); fix the manifest or the URLconf.",
                        id="platform_shell.E001"))
                    break
    for order, slugs in sorted(orders.items()):
        if len(slugs) > 1:
            messages.append(Warning(f"Apps share navigation order {order}: {', '.join(sorted(slugs))}.",
                                    hint="Order falls back to slug; set distinct orders.", id="platform_shell.W001"))
    capabilities = {c for m in registry.all() for c in m.capabilities}
    for declaration in declarations.all():
        if declaration.app_slug is not None and registry.get(declaration.app_slug) is None:
            messages.append(Error(f"Presentation '{declaration.presentation_id}' references unknown app "
                                  f"'{declaration.app_slug}'.", id="platform_shell.E002"))
        if declaration.presentation_id in capabilities:
            messages.append(Error(f"Presentation id '{declaration.presentation_id}' collides with a declared "
                                  "capability.", id="platform_shell.E003"))
        if declaration.adapter:
            module, _, func = declaration.adapter.partition(":")
            try:
                from importlib import import_module
                if not callable(getattr(import_module(module), func, None)):
                    raise ImportError(func)
            except ImportError:
                messages.append(Error(f"Presentation adapter '{declaration.adapter}' cannot be imported.",
                                      id="platform_shell.E004"))
    return messages


@register(Tags.urls)
def check_platform_registry(app_configs=None, **kwargs):
    return platform_checks()
