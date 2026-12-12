"""ADR-022: install ownership, grants and integrity triggers for the AI ledger.

Run ONLY by the owner (a role that may own tables). Idempotent. ``--dry-run``
prints the SQL without executing it.

Effect (PostgreSQL):
* all ``ai_ledger_*`` tables are owned by ``--owner-role`` (NOLOGIN group role);
* ``--app-role`` gets SELECT, INSERT, UPDATE only: no DELETE, TRUNCATE,
  REFERENCES or TRIGGER, and no DDL because it owns nothing;
* reservation UPDATEs are limited to the valid financial transitions;
  identity and amount columns are immutable; finalized rows are final;
* account configuration columns may only be changed by members of the owner role;
* ExternalUsageRecord is insert-only; ``rollback:`` notes are unique;
* DELETE on any ledger table is refused unless BOTH the session sets
  ``vorneq.ledger_maintenance = on`` AND the session user is a member of the
  owner role. The application role is not a member, so it cannot enable it.
"""
import re

from django.core.management.base import BaseCommand, CommandError
from django.db import connections, transaction

from apps.ai_ledger.router import LEDGER_ALIAS

ROLE = re.compile(r"[a-z_][a-z0-9_]{0,62}\Z")
TABLES = ("ai_ledger_budgetaccount", "ai_ledger_budgetreservation", "ai_ledger_externalusagerecord",
          "ai_ledger_productionimageusage", "ai_ledger_providertariff", "ai_ledger_providerbudgetaccount",
          "ai_ledger_providerboundreservation")


def trigger_sql(owner):
    is_owner = f"pg_has_role(session_user, '{owner}', 'MEMBER')"
    return [
        f"""CREATE OR REPLACE FUNCTION vorneq_ledger_no_delete() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF coalesce(current_setting('vorneq.ledger_maintenance', true), '') = 'on' AND {is_owner} THEN
    RETURN OLD;
  END IF;
  RAISE EXCEPTION 'ledger rows are never deleted (%)', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
END $$""",
        """CREATE OR REPLACE FUNCTION vorneq_ledger_reservation_transition() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.id IS DISTINCT FROM OLD.id OR NEW.account_id IS DISTINCT FROM OLD.account_id
     OR NEW.environment IS DISTINCT FROM OLD.environment OR NEW.service_id IS DISTINCT FROM OLD.service_id
     OR NEW.git_sha IS DISTINCT FROM OLD.git_sha OR NEW.actor_id IS DISTINCT FROM OLD.actor_id
     OR NEW.reserved_micro IS DISTINCT FROM OLD.reserved_micro OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
    RAISE EXCEPTION 'ledger reservation identity/amount is immutable' USING ERRCODE = 'check_violation';
  END IF;
  IF OLD.status = 'reserved' AND NEW.status IN ('finalized', 'uncertain') THEN
    NULL;
  ELSIF OLD.status = 'uncertain' AND NEW.status = 'finalized' AND NEW.outcome LIKE 'reconciled:%' THEN
    NULL;
  ELSE
    RAISE EXCEPTION 'invalid ledger transition % -> %', OLD.status, NEW.status USING ERRCODE = 'check_violation';
  END IF;
  IF NEW.status = 'finalized' AND (NEW.observed_micro IS NULL OR NEW.observed_micro < 0) THEN
    RAISE EXCEPTION 'finalized reservation needs observed_micro >= 0' USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$""",
        f"""CREATE OR REPLACE FUNCTION vorneq_ledger_account_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (NEW.ledger_id, NEW.currency, NEW.total_allowance_micro, NEW.safety_reserve_micro, NEW.consumed_before_micro,
      NEW.model_id, NEW.input_price_micro_per_mtok, NEW.output_price_micro_per_mtok, NEW.allowed_environments)
     IS DISTINCT FROM
     (OLD.ledger_id, OLD.currency, OLD.total_allowance_micro, OLD.safety_reserve_micro, OLD.consumed_before_micro,
      OLD.model_id, OLD.input_price_micro_per_mtok, OLD.output_price_micro_per_mtok, OLD.allowed_environments)
     AND NOT {is_owner} THEN
    RAISE EXCEPTION 'ledger account configuration is owner-only' USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN NEW;
END $$""",
        """CREATE OR REPLACE FUNCTION vorneq_ledger_insert_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'ledger table % is insert-only', TG_TABLE_NAME USING ERRCODE = 'insufficient_privilege';
END $$""",
        "DROP INDEX IF EXISTS ai_ledger_ext_rollback_note_uniq",
        "CREATE UNIQUE INDEX IF NOT EXISTS ai_ledger_ext_marker_note_uniq "
        "ON ai_ledger_externalusagerecord (note) WHERE note LIKE 'rollback:%' OR note LIKE 'allocation:%'",
        "DROP TRIGGER IF EXISTS vorneq_res_transition ON ai_ledger_budgetreservation",
        "CREATE TRIGGER vorneq_res_transition BEFORE UPDATE ON ai_ledger_budgetreservation "
        "FOR EACH ROW EXECUTE FUNCTION vorneq_ledger_reservation_transition()",
        "DROP TRIGGER IF EXISTS vorneq_acc_guard ON ai_ledger_budgetaccount",
        "CREATE TRIGGER vorneq_acc_guard BEFORE UPDATE ON ai_ledger_budgetaccount "
        "FOR EACH ROW EXECUTE FUNCTION vorneq_ledger_account_guard()",
        "DROP TRIGGER IF EXISTS vorneq_ext_insert_only ON ai_ledger_externalusagerecord",
        "CREATE TRIGGER vorneq_ext_insert_only BEFORE UPDATE ON ai_ledger_externalusagerecord "
        "FOR EACH ROW EXECUTE FUNCTION vorneq_ledger_insert_only()",
    ]


def delete_guard_sql(tables):
    out = []
    for t in tables:
        out.append(f"DROP TRIGGER IF EXISTS vorneq_no_delete ON {t}")
        out.append(f"CREATE TRIGGER vorneq_no_delete BEFORE DELETE ON {t} "
                   "FOR EACH ROW EXECUTE FUNCTION vorneq_ledger_no_delete()")
        out.append(f"DROP TRIGGER IF EXISTS vorneq_no_truncate ON {t}")
        out.append(f"CREATE TRIGGER vorneq_no_truncate BEFORE TRUNCATE ON {t} "
                   "FOR EACH STATEMENT EXECUTE FUNCTION vorneq_ledger_no_delete()")
    return out


def grant_sql(tables, owner, app):
    out = [f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{owner}') "
           f"THEN CREATE ROLE {owner} NOLOGIN; END IF; END $$"]
    for t in tables:
        out += [f"ALTER TABLE {t} OWNER TO {owner}",
                f"REVOKE ALL ON {t} FROM {app}",
                f"GRANT SELECT, INSERT, UPDATE ON {t} TO {app}"]
    out.append(f"DO $$ BEGIN IF pg_has_role('{app}', '{owner}', 'MEMBER') THEN "
               f"RAISE EXCEPTION 'application role must not be a member of the ledger owner role'; END IF; END $$")
    return out


def verify(cur, tables, owner, app):
    """Return a list of problems; empty means every guard is in place."""
    problems = []
    expected = {("ai_ledger_budgetreservation", "vorneq_res_transition"),
                ("ai_ledger_budgetaccount", "vorneq_acc_guard"),
                ("ai_ledger_externalusagerecord", "vorneq_ext_insert_only")}
    expected |= {(t, "vorneq_no_delete") for t in tables} | {(t, "vorneq_no_truncate") for t in tables}
    cur.execute("SELECT c.relname, t.tgname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
                "WHERE NOT t.tgisinternal AND t.tgname LIKE 'vorneq_%%'")
    missing = expected - set(cur.fetchall())
    if missing:
        problems.append("TRIGGERS_MISSING")
    if app is not None:
        for t in tables:
            cur.execute("SELECT has_table_privilege(%s, %s, 'DELETE') OR has_table_privilege(%s, %s, 'TRUNCATE'),"
                        " pg_get_userbyid(c.relowner) FROM pg_class c WHERE c.relname = %s", [app, t, app, t, t])
            can_delete, table_owner = cur.fetchone()
            if can_delete:
                problems.append(f"APP_CAN_DELETE:{t}")
            if table_owner != owner:
                problems.append(f"OWNER_MISMATCH:{t}")
        cur.execute("SELECT pg_has_role(%s, %s, 'MEMBER')", [app, owner])
        if cur.fetchone()[0]:
            problems.append("APP_IS_OWNER_MEMBER")
    return problems


class Command(BaseCommand):
    help = "Install ledger ownership, grants and integrity triggers (owner only, idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--owner-role", default="vorneq_ledger_owner")
        parser.add_argument("--app-role", required=False)
        parser.add_argument("--database", default=LEDGER_ALIAS)
        parser.add_argument("--triggers-only", action="store_true",
                            help="skip ownership/grants (e.g. tests without separate roles)")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **o):
        owner, app = o["owner_role"], o.get("app_role")
        if not ROLE.fullmatch(owner) or (app is not None and not ROLE.fullmatch(app)):
            raise CommandError("INVALID_ROLE_NAME")
        if not o["triggers_only"] and not app:
            raise CommandError("APP_ROLE_REQUIRED")
        if app == owner:
            raise CommandError("APP_ROLE_MUST_DIFFER_FROM_OWNER")
        conn = connections[o["database"]]
        if conn.vendor != "postgresql":
            raise CommandError("POSTGRESQL_REQUIRED")
        present = set(conn.introspection.table_names())
        tables = [t for t in TABLES if t in present]
        if not {"ai_ledger_budgetaccount", "ai_ledger_budgetreservation",
                "ai_ledger_externalusagerecord"} <= set(tables):
            raise CommandError("LEDGER_TABLES_MISSING")
        sql = trigger_sql(owner) + delete_guard_sql(tables)
        if not o["triggers_only"]:
            sql = grant_sql(tables, owner, app) + sql
        if o["dry_run"]:
            self.stdout.write(";\n".join(sql) + ";")
            return
        # All-or-nothing: PostgreSQL DDL, CREATE ROLE, GRANT and triggers are
        # transactional. A failure anywhere (or a failed verification) rolls back
        # every statement, so the database is never left half-guarded.
        with transaction.atomic(using=o["database"]):
            with conn.cursor() as cur:
                for stmt in sql:
                    cur.execute(stmt)
                problems = verify(cur, tables, owner, None if o["triggers_only"] else app)
            if problems:
                raise CommandError("LEDGER_GUARDS_VERIFICATION_FAILED " + ",".join(problems))
        self.stdout.write(f"LEDGER_GUARDS_INSTALLED tables={len(tables)}")
