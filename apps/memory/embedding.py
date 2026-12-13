"""Embedding provider interface - MOCK ONLY in MEMORY-01.

The mock vector is a hash of the normalized text. It is structural test data
and NOT semantic similarity; nothing in MEMORY-01 ranks by it. Any configured
provider other than "mock" fails closed (no paid embedding API exists here).
"""
import hashlib

from django.conf import settings

from . import normalize


class EmbeddingUnavailable(Exception):
    pass


class MockEmbeddingProvider:
    name = "mock"
    semantic = False
    dimensions = 16

    def embed(self, text):
        digest = hashlib.sha256(normalize.normalize(text).encode("utf-8")).digest()
        return tuple(b / 255 for b in digest[:self.dimensions])


def provider():
    if getattr(settings, "VORNEQ_MEMORY_EMBEDDING_PROVIDER", "mock") != "mock":
        raise EmbeddingUnavailable("only the mock embedding provider exists")
    return MockEmbeddingProvider()
