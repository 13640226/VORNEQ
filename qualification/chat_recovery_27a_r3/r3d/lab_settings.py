"""Minimal isolated real-model migration harness, not product settings."""
import os
from pathlib import Path
assert os.environ.get("VORNEQ_K_R1_LAB")=="SYNTHETIC_ONLY"
assert not any(os.environ.get(k) for k in ("DATABASE_URL","AI_LEDGER_DATABASE_URL","VORNEQ_AI_LEDGER_DATABASE_URL","OPENAI_API_KEY","RENDER_SERVICE_ID"))
SECRET_KEY="synthetic-only"
INSTALLED_APPS=["django.contrib.auth","django.contrib.contenttypes","apps.ai_core.apps.AICoreConfig","apps.ai_ledger.apps.AILedgerConfig"]
DATABASES={k:{"ENGINE":"django.db.backends.sqlite3","NAME":":memory:"} for k in ("default","ai_ledger")}
DATABASE_ROUTERS=["apps.ai_ledger.router.AILedgerRouter"]
DEFAULT_AUTO_FIELD="django.db.models.BigAutoField"
USE_TZ=True
VORNEQ_ENV="development"
