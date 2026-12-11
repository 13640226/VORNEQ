"""Domain presentation declarations (V11.1F-B1).

Subordinate to the canonical PlatformRegistry, following the existing
ExecutableCapabilityRegistry / ArtifactReadPolicyRegistry pattern:

* it declares no app, no route and no capability — apps stay in PlatformRegistry
  and executable providers stay in ExecutableCapabilityRegistry;
* a declaration that names an ``app_slug`` must reference a registered app;
* presentation ids live in their own ``ui.`` namespace and may never equal a
  declared AppManifest capability (descriptive or executable);
* the adapter is a dotted path to a read-only domain function
  ``adapter(request) -> Availability``, imported lazily at evaluation time.
"""

from dataclasses import dataclass

from apps.platform_shell.registry import PlatformRegistry, registry as platform_registry

from .contract import PRESENTATION_ID_PREFIX, Readiness


@dataclass(frozen=True, slots=True)
class PresentationDeclaration:
    presentation_id: str
    title: object
    category: str
    readiness: Readiness
    adapter: str | None = None
    app_slug: str | None = None
    public: bool = False
    order: int = 100


class PresentationDeclarationRegistry:
    def __init__(self, registry: PlatformRegistry = platform_registry) -> None:
        self.platform_registry = registry
        self._declarations: dict[str, PresentationDeclaration] = {}
        self._frozen = False

    def _declared_capabilities(self) -> set[str]:
        return {cap for manifest in self.platform_registry.all() for cap in manifest.capabilities}

    def register(self, declaration: PresentationDeclaration) -> None:
        if self._frozen:
            raise RuntimeError("Presentation declarations are frozen.")
        if not isinstance(declaration, PresentationDeclaration):
            raise TypeError("Expected a PresentationDeclaration.")
        pid = declaration.presentation_id
        if type(pid) is not str or not pid.startswith(PRESENTATION_ID_PREFIX) or pid != pid.strip() \
                or len(pid) <= len(PRESENTATION_ID_PREFIX):
            raise ValueError("Presentation ids must use the 'ui.' namespace.")
        if pid in self._declarations:
            raise ValueError(f"Duplicate presentation id: {pid}")
        if pid in self._declared_capabilities():
            raise ValueError(f"Presentation id collides with a declared capability: {pid}")
        if not isinstance(declaration.readiness, Readiness):
            raise ValueError("readiness must be a Readiness member.")
        if declaration.app_slug is not None and self.platform_registry.get(declaration.app_slug) is None:
            raise ValueError(f"Unknown app slug for presentation: {declaration.app_slug}")
        if declaration.readiness in (Readiness.RELEASED, Readiness.RESTRICTED_PREVIEW) and not declaration.adapter:
            raise ValueError("Operational presentation entries require a domain adapter.")
        if declaration.adapter is not None and (type(declaration.adapter) is not str
                                                or declaration.adapter.count(":") != 1):
            raise ValueError("adapter must be 'module.path:function'.")
        self._declarations[pid] = declaration

    def freeze(self) -> None:
        self._frozen = True

    @property
    def frozen(self) -> bool:
        return self._frozen

    def get(self, pid: str) -> PresentationDeclaration | None:
        return self._declarations.get(pid)

    def all(self) -> tuple[PresentationDeclaration, ...]:
        return tuple(sorted(self._declarations.values(), key=lambda d: (d.order, d.presentation_id)))


presentation_declarations = PresentationDeclarationRegistry()
