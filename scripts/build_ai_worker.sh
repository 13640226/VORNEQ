#!/usr/bin/env bash
# Candidate dedicated Worker build only. Do not select in Render without owner approval.
set -euo pipefail
cd "$(dirname "$0")/.."
python -c 'import platform,sys; sys.exit(0 if sys.version_info[:3] == (3,14,3) and platform.system()=="Linux" and platform.machine()=="x86_64" else "WORKER_PLATFORM_REFUSED")'
test ! -e .worker-venv
wheels="$(mktemp -d)"
trap 'rm -rf -- "$wheels"' EXIT
python -m pip --isolated download --index-url https://pypi.org/simple --disable-pip-version-check --no-cache-dir --only-binary=:all: --require-hashes -r requirements-worker.lock -d "$wheels"
python -m venv .worker-venv
.worker-venv/bin/python -m pip --isolated install --disable-pip-version-check --no-index --find-links "$wheels" --only-binary=:all: --require-hashes -r requirements-worker.lock
.worker-venv/bin/python -m pip check
.worker-venv/bin/python scripts/verify_worker_dependencies.py
