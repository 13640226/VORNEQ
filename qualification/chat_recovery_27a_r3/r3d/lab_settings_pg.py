"""Isolated native PostgreSQL model harness, never hosted settings."""
from lab_settings import *
assert os.environ.get("VORNEQ_K_R1_PG")=="LOCAL_LOOPBACK_ONLY"
DATABASES={k:{"ENGINE":"django.db.backends.postgresql","NAME":name,"HOST":"127.0.0.1",
              "USER":"postgres","PASSWORD":"synthetic-03kr3d-only","OPTIONS":{"connect_timeout":5}}
           for k,name in (("default","test_chat03kr3d_app"),("ai_ledger","test_chat03kr3d_ledger"))}
