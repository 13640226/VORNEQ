#!/usr/bin/env bash
# Build a downstream, provenance-labelled Pillow wheel: the official Pillow
# 13.0.0 release source plus ONLY the upstream CVE-2026-137940 fix
# (upstream commit f1d7ae17507a9131ee5f7599dd045a6ef4d40e08, PR #10641),
# applied as a checked-in, SHA-256-verified patch. This script runs inside an
# ephemeral Python 3.14.3 Bookworm container. It does NOT modify VORNEQ
# runtime dependency locks.
set -euo pipefail

# Commit behind the official upstream tag 13.0.0.
readonly UPSTREAM_SHA="293218ad059d994baf1777d882911bed6a49704a"
readonly UPSTREAM_TAG="13.0.0"
readonly FIX_COMMIT="f1d7ae17507a9131ee5f7599dd045a6ef4d40e08"
readonly PATCH_FILE="patches/pillow/CVE-2026-137940.patch"
readonly PATCH_SHA256="f40f1604899f597df9ecaf5ade2b03b85eda5883f18040fe61bc38dff1010060"
readonly WHEEL_VERSION="13.0.0+vorneq.cve2026137940.1"
readonly SOURCE_DIR="/pillow-src"
readonly REPO_DIR="/repo"
readonly OUT_DIR="/out"
readonly BUILD_VENV="/tmp/pillow-build-venv"
readonly TEST_VENV="/tmp/pillow-test-venv"
readonly BUILD_WHEELS="/tmp/build-wheels"
readonly BUILD_SOURCE="/tmp/pillow-source"

test "$(python -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')" = "3.14.3"
test "$(uname -m)" = "x86_64"

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends \
  build-essential pkg-config git \
  libjpeg62-turbo-dev zlib1g-dev libtiff-dev libfreetype6-dev \
  libwebp-dev libopenjp2-7-dev liblcms2-dev \
  libharfbuzz-dev libfribidi-dev libraqm-dev libxcb1-dev \
  libavif-dev libjxl-dev libimagequant-dev
rm -rf /var/lib/apt/lists/*

test "$(git -c safe.directory="$SOURCE_DIR" -C "$SOURCE_DIR" rev-parse HEAD)" = "$UPSTREAM_SHA"
test -f "$SOURCE_DIR/src/_imagingmath.c"
test -f "$SOURCE_DIR/Tests/test_imagemath_lambda_eval.py"
test "$(sha256sum "$REPO_DIR/$PATCH_FILE" | awk '{print $1}')" = "$PATCH_SHA256"

mkdir -p "$OUT_DIR" "$BUILD_WHEELS"
python -m pip download --disable-pip-version-check --no-cache-dir \
  --only-binary=:all: --require-hashes \
  -r "$REPO_DIR/requirements-pillow-build.lock" -d "$BUILD_WHEELS"

python -m venv "$BUILD_VENV"
"$BUILD_VENV/bin/python" -m pip install --disable-pip-version-check \
  --no-index --find-links "$BUILD_WHEELS" --only-binary=:all: \
  --require-hashes -r "$REPO_DIR/requirements-pillow-build.lock"

cp -a "$SOURCE_DIR" "$BUILD_SOURCE"
git -c safe.directory="$BUILD_SOURCE" -C "$BUILD_SOURCE" apply --check "$REPO_DIR/$PATCH_FILE"
git -c safe.directory="$BUILD_SOURCE" -C "$BUILD_SOURCE" apply "$REPO_DIR/$PATCH_FILE"
grep -q '(v2) == -1 && (v1) == INT32_MIN' "$BUILD_SOURCE/src/_imagingmath.c"
python - "$BUILD_SOURCE/src/PIL/_version.py" "$WHEEL_VERSION" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
old = '__version__ = "13.0.0"'
new = f'__version__ = "{sys.argv[2]}"'
if text.count(old) != 1:
    raise SystemExit("UPSTREAM_VERSION_ANCHOR_MISMATCH")
path.write_text(text.replace(old, new), encoding="utf-8")
PY

chown -R nobody:nogroup "$BUILD_SOURCE" "$OUT_DIR" "$BUILD_VENV"
su -s /bin/bash nobody -c "
  set -euo pipefail
  export HOME=/tmp
  export PIP_NO_INDEX=1
  cd '$BUILD_SOURCE'
  '$BUILD_VENV/bin/python' -m pip wheel --disable-pip-version-check \
    --no-deps --no-build-isolation --no-index --wheel-dir '$OUT_DIR' .
"

wheel="$(find "$OUT_DIR" -maxdepth 1 -type f -name 'pillow-13.0.0+vorneq.cve2026137940.1-*.whl' -print -quit)"
test -n "$wheel"

python -m venv "$TEST_VENV"
chown -R nobody:nogroup "$TEST_VENV"
su -s /bin/bash nobody -c "
  set -euo pipefail
  export HOME=/tmp
  export PIP_NO_INDEX=1
  '$TEST_VENV/bin/python' -m pip install --disable-pip-version-check --no-deps '$wheel'
  '$TEST_VENV/bin/python' - <<'PY'
from PIL import Image, ImageMath, __version__, features

assert __version__ == '13.0.0+vorneq.cve2026137940.1', __version__
minimum = Image.new('I', (1, 1), -(2**31))
minus_one = Image.new('I', (1, 1), -1)
quotient = ImageMath.lambda_eval(
    lambda args: args['M'] / args['N'], M=minimum, N=minus_one
)
remainder = ImageMath.lambda_eval(
    lambda args: args['M'] % args['N'], M=minimum, N=minus_one
)
assert quotient.getpixel((0, 0)) == -(2**31)
assert remainder.getpixel((0, 0)) == 0

required = ('jpg', 'zlib', 'libtiff', 'freetype2', 'webp',
            'jpg_2000', 'littlecms2', 'raqm')
missing = [name for name in required if not features.check(name)]
if missing:
    raise SystemExit('REQUIRED_PILLOW_FEATURES_MISSING: ' + ','.join(missing))
print('PILLOW_VERSION=' + __version__)
print('IMAGEMATH_INT32_MIN_DIVISION=PASS')
print('IMAGEMATH_INT32_MIN_MODULO=PASS')
print('REQUIRED_FEATURES=' + ','.join(required))
PY
  '$TEST_VENV/bin/python' -m pip check
"

(
  cd "$OUT_DIR"
  sha256sum "$(basename "$wheel")" > SHA256SUMS
  {
    echo "schema_version=2"
    echo "repository=${VORNEQ_REPOSITORY:-N/A}"
    echo "repository_commit=${VORNEQ_COMMIT:-N/A}"
    echo "workflow_run_id=${VORNEQ_RUN_ID:-N/A}"
    echo "workflow_run_attempt=${VORNEQ_RUN_ATTEMPT:-N/A}"
    echo "upstream_repository=https://github.com/python-pillow/Pillow"
    echo "upstream_tag=$UPSTREAM_TAG"
    echo "upstream_commit=$UPSTREAM_SHA"
    echo "security_fix_commit=$FIX_COMMIT"
    echo "patch_file=$PATCH_FILE"
    echo "patch_sha256=$PATCH_SHA256"
    echo "downstream_distribution_version=$WHEEL_VERSION"
    echo "wheel_filename=$(basename "$wheel")"
    echo "wheel_sha256=$(sha256sum "$(basename "$wheel")" | awk '{print $1}')"
    echo "platform_tag=linux_x86_64 (not manylinux; links Debian bookworm system libraries)"
    echo "timestamp_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "python=$(python --version 2>&1)"
    echo "architecture=$(uname -m)"
    echo "compiler=$(cc --version | head -n 1)"
    echo "base_image=python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0"
    echo "build_lock_sha256=$(sha256sum "$REPO_DIR/requirements-pillow-build.lock" | awk '{print $1}')"
    echo "apt_packages:"
    dpkg-query -W -f='${binary:Package}=${Version}\n' | sort
  } > BUILD-PROVENANCE.txt
)
