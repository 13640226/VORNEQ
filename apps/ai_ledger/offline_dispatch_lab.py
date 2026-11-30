"""Durable *offline fixture* journal, intentionally disconnected from Django Ledger.

No real-money accounts, external transport, SDK, credentials, or live authorization.
The trusted test operator owns a new disposable SQLite file. Never use a live DB.
"""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from apps.ai_core.providers import claude_offline
from .offline_dispatch_contract import LabRefused, bind, observed_units

_IDENTITY = "VORNEQ_OFFLINE_DISPATCH_LAB_V1"
_MAX_BUDGET = 10**12


class OfflineJournal:
    def __init__(self, path, *, create_budget=None):
        self.path = Path(path).resolve()
        if self.path.name != "vorneq-offline-dispatch.sqlite3":
            raise LabRefused("dedicated fixture filename required")
        if create_budget is not None:
            if type(create_budget) is not int or not 1 <= create_budget <= _MAX_BUDGET:
                raise LabRefused("invalid synthetic budget")
            # Exclusive create; never initialize or overwrite an existing DB.
            try:
                self.path.touch(exist_ok=False, mode=0o600)
            except OSError:
                raise LabRefused("fixture journal already exists or unavailable") from None
            with self._transaction(check_identity=False) as db:
                db.execute("CREATE TABLE lab (identity TEXT PRIMARY KEY, budget INTEGER NOT NULL)")
                db.execute("INSERT INTO lab VALUES (?, ?)", (_IDENTITY, create_budget))
                db.execute("""CREATE TABLE receipts (
                    request_id TEXT PRIMARY KEY, binding TEXT NOT NULL,
                    actor INTEGER NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
                    tariff TEXT NOT NULL, body_sha256 TEXT NOT NULL,
                    reserved INTEGER NOT NULL CHECK(reserved > 0),
                    state TEXT NOT NULL CHECK(state IN ('RESERVED','DISPATCHED','FINALIZED','UNCERTAIN')),
                    observed INTEGER CHECK(observed >= 0 AND observed <= reserved),
                    CHECK((state = 'FINALIZED' AND observed IS NOT NULL)
                          OR (state <> 'FINALIZED' AND observed IS NULL)))""")
        else:
            with self._transaction():
                pass

    @contextmanager
    def _transaction(self, *, check_identity=True):
        # mode=rw refuses missing DB; the only creator is exclusive initialization.
        db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True,
                             isolation_level=None, timeout=5)
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            if check_identity:
                rows = db.execute("SELECT identity, budget FROM lab").fetchall()
                if len(rows) != 1 or rows[0][0] != _IDENTITY or not 1 <= rows[0][1] <= _MAX_BUDGET:
                    raise LabRefused("wrong fixture database")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def reserve(self, plan, *, request_id, actor_id):
        bound = bind(plan, request_id=request_id, actor_id=actor_id)
        with self._transaction() as db:
            if db.execute("SELECT 1 FROM receipts WHERE request_id=?", (str(request_id),)).fetchone():
                raise LabRefused("duplicate request id")
            budget = db.execute("SELECT budget FROM lab").fetchone()[0]
            committed = db.execute("""SELECT COALESCE(SUM(
                CASE WHEN state='FINALIZED' THEN observed ELSE reserved END),0)
                FROM receipts""").fetchone()[0]
            if committed + bound.reserved_units > budget:
                raise LabRefused("synthetic budget exhausted")
            db.execute("""INSERT INTO receipts VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'RESERVED', NULL)""",
                       (str(request_id), bound.binding_sha256, actor_id, bound.provider_id,
                        bound.model_id, bound.tariff_version, bound.body_sha256, bound.reserved_units))
        return bound

    @staticmethod
    def _identity(bound):
        return (str(bound.request_id), bound.binding_sha256, bound.actor_id,
                bound.provider_id, bound.model_id, bound.tariff_version,
                bound.body_sha256, bound.reserved_units)

    def _consume(self, bound):
        with self._transaction() as db:
            changed = db.execute("""UPDATE receipts SET state='DISPATCHED'
                WHERE request_id=? AND binding=? AND actor=? AND provider=? AND model=?
                AND tariff=? AND body_sha256=? AND reserved=? AND state='RESERVED'""",
                                 self._identity(bound)).rowcount
            if changed != 1:
                raise LabRefused("fixture dispatch denied or already consumed")
        # Commit before processing the response. A crash retains the full reserve.

    def _settle(self, bound, amount):
        state = "UNCERTAIN" if amount is None else "FINALIZED"
        with self._transaction() as db:
            changed = db.execute("""UPDATE receipts SET state=?, observed=?
                WHERE request_id=? AND binding=? AND actor=? AND provider=? AND model=?
                AND tariff=? AND body_sha256=? AND reserved=? AND state='DISPATCHED'""",
                                 (state, amount, *self._identity(bound))).rowcount
            if changed != 1:
                raise LabRefused("fixture settlement not acknowledged")

    def dispatch_fixture(self, plan, *, request_id, actor_id, raw):
        """One synthetic decode only. No injected transport/callback or retry."""
        bound = bind(plan, request_id=request_id, actor_id=actor_id)
        self._consume(bound)
        try:
            result = claude_offline.decode(plan, raw)
            amount = observed_units(bound, result.usage)
        except BaseException:
            self._settle(bound, None)
            raise
        self._settle(bound, amount)
        return result

    def snapshot(self, request_id):
        """Read-only diagnostic; no prompt, credentials or provider response."""
        with self._transaction() as db:
            return db.execute("""SELECT state, reserved, observed FROM receipts
                WHERE request_id=?""", (str(request_id),)).fetchone()
