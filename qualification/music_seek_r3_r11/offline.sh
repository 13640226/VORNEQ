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
print("SEEK_R11_EGRESS_PROBE_PASS", flush=True)
PY
cp -r /src /tmp/app
cd /tmp/app
python3 -m venv /tmp/seek-venv
PATH=/tmp/seek-venv/bin:$PATH
export PATH
python -m pip --isolated install --no-index --find-links /w --require-hashes --only-binary=:all: \
    -r requirements-ci.lock -r requirements-file-intake.lock -r qualification/music_seek_r3_r11/browser.lock
python -m pip check
for po in $(find . -path ./node_modules -prune -o -name django.po -print); do
    pybabel compile -i "$po" -o "${po%.po}.mo"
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
printf 'SEEK_R11_BROWSER_BINARY=%s SHA256=%s\n' "$SEEK_BROWSER_BINARY" "$SEEK_BROWSER_SHA256"
python -m qualification.music_seek_r3_r11.run_browser
