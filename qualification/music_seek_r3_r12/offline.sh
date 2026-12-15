#!/bin/sh
set -eu
export HOME=/tmp
test "$(id -u)" != 0
if command -v sudo >/dev/null 2>&1; then echo "sudo present; fail closed" >&2; exit 1; fi
python3 - <<'PY'
import os, socket, sys
assert sys.version_info[:2] == (3, 12)
assert not os.environ.get("MOZ_DISABLE_CONTENT_SANDBOX")
for name in ("pypi.org", "github.com"):
    try:
        socket.create_connection((name, 443), timeout=5).close()
    except OSError:
        continue
    raise SystemExit("external egress available")
print("SEEK_R12_EGRESS_PROBE_PASS", flush=True)
PY
cp -r /src /tmp/app
cd /tmp/app
# The browser image lacks ensurepip. Do not install system packages or use sudo.
# The separate pinned Python container installed verified wheels into /deps.
python3 -m venv --without-pip /tmp/seek-venv
PATH=/tmp/seek-venv/bin:$PATH
PYTHONPATH=/deps
PYTHONNOUSERSITE=1
export PATH PYTHONPATH PYTHONNOUSERSITE
python - <<'PY'
import importlib
import sys
from pathlib import Path
assert sys.version_info[:2] == (3, 12)
assert sys.prefix != sys.base_prefix
for name in ("django", "psycopg2", "playwright", "greenlet", "pyee", "babel"):
    mod = importlib.import_module(name)
    assert Path(mod.__file__).resolve().is_relative_to(Path("/deps")), name
print("SEEK_R12_BROWSER_DEPENDENCY_IMPORTS_PASS", flush=True)
PY
for po in $(find . -path ./node_modules -prune -o -name django.po -print); do
    python -c 'from babel.messages.frontend import main; main()' compile -i "$po" -o "${po%.po}.mo"
done
# Binaries are from the immutable, digest-pinned browser image. No runtime download.
SEEK_BROWSER_BINARY="$(python - <<'PY'
import os
from pathlib import Path
from playwright.sync_api import sync_playwright
engine = os.environ["SEEK_BROWSER_ENGINE"]
assert engine in ("chromium", "firefox")
with sync_playwright() as pw:
    path = Path(getattr(pw, engine).executable_path).resolve(strict=True)
    assert path.is_relative_to(Path("/ms-playwright"))
    print(path)
PY
)"
SEEK_BROWSER_SHA256="$(sha256sum "$SEEK_BROWSER_BINARY" | cut -d ' ' -f1)"
export SEEK_BROWSER_BINARY SEEK_BROWSER_SHA256
printf 'SEEK_R12_BROWSER_BINARY=%s SHA256=%s\n' "$SEEK_BROWSER_BINARY" "$SEEK_BROWSER_SHA256"
python -m qualification.music_seek_r3_r11.run_browser
