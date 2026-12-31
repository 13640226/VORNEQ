"""Validate complete Worker pins and selected wheel hashes in an offline venv."""
import importlib.metadata as md
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Test-only pins that live in requirements-ci.lock (offline governance tests) but must never
# enter the Worker runtime or the Django production manifest. Enforced positively in verify().
CI_ONLY_PINS = {"rfc8785"}
sys.path.insert(0, str(ROOT))
from apps.ai_core.image_generation.worker_dependency_lock import read_worker_lock


def base_pins():
    pins = {}
    current = None
    for line in (ROOT / "requirements-ci.lock").read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([a-zA-Z0-9_.-]+)==([^\s\\]+)", line)
        if match:
            name, version = match.groups()
            current = re.sub(r"[-_.]+", "-", name).lower()
            pins[current] = (version, set())
        if current:
            pins[current][1].update(re.findall(r"--hash=sha256:([0-9a-f]{64})", line))
    pins.pop("babel", None)
    for name in CI_ONLY_PINS:
        pins.pop(name, None)
    return pins


def verify():
    pins = read_worker_lock(ROOT / "requirements-worker.lock")
    for name, (wanted, hashes) in base_pins().items():
        if name not in pins or pins[name][0] != wanted or pins[name][1] not in hashes:
            raise SystemExit("WORKER_BASE_PIN_OR_HASH_DRIFT: " + name)
    for name in CI_ONLY_PINS:
        if name in pins:
            raise SystemExit("CI_ONLY_PIN_IN_WORKER_LOCK: " + name)
    production = {re.sub(r"[-_.]+", "-", m.group(1)).lower()
                  for m in re.finditer(r"^([A-Za-z0-9_.-]+)", (ROOT / "requirements.txt").read_text(encoding="utf-8"), re.M)}
    for name in CI_ONLY_PINS:
        if name in production:
            raise SystemExit("CI_ONLY_PIN_IN_PRODUCTION_MANIFEST: " + name)
    if pins.get("openai", (None,))[0] != "3.49.0":
        raise SystemExit("WORKER_SDK_PIN_MISMATCH")
    installed = {re.sub(r"[-_.]+", "-", d.metadata["Name"]).lower(): d.version
                 for d in md.distributions()}
    # pip is venv bootstrap tooling, not an application dependency.
    installed.pop("pip", None)
    if installed != {name: pin[0] for name, pin in pins.items()}:
        raise SystemExit("WORKER_INSTALLED_SET_MISMATCH")
    from apps.ai_core.image_generation.providers import verify_openai_sdk_import
    verify_openai_sdk_import()
    import django
    if django.get_version() != "5.2.20":
        raise SystemExit("WORKER_DJANGO_VERSION_MISMATCH")
    print("WORKER_DEPENDENCY_PARITY_PASS packages=" + str(len(pins)))


if __name__ == "__main__":
    verify()
