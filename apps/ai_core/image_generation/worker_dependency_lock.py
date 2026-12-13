"""Strict single-platform Worker lock parser; no network or installation."""
import re
from pathlib import Path

LINE = re.compile(r"([a-z0-9]+(?:-[a-z0-9]+)*)==([A-Za-z0-9.!+_-]+) --hash=sha256:([0-9a-f]{64})")


def read_worker_lock(path):
    pins = {}
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        if not raw or raw.startswith("#"):
            continue
        match = LINE.fullmatch(raw)
        if not match:
            raise ValueError("invalid Worker lock line")
        name, version, digest = match.groups()
        if name in pins:
            raise ValueError("duplicate Worker lock package")
        pins[name] = (version, digest)
    if not pins:
        raise ValueError("empty Worker lock")
    return pins
