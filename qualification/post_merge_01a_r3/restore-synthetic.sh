#!/usr/bin/env bash
set -euo pipefail
test "$(id -u)" != 0
export LC_ALL=C
if (exec 3<>/dev/tcp/github.com/443) 2>/dev/null; then exit 1; fi
echo "R3_RESTORE_EGRESS_BLOCKED PASS"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
sql() { psql -X -v ON_ERROR_STOP=1 -h "$1" -U vorneq -d "$2" "${@:3}"; }
identity() {
  test "$(sql "$1" "$2" -Atc "SELECT current_database() || '|' || current_user || '|' || current_setting('server_version_num') || '|' || current_setting('fsync') || '|' || current_setting('synchronous_commit')")" = "$2|vorneq|180007|on|on"
}
snapshot() {
  local host="$1" db="$2" out="$3"
  pg_dump -h "$host" -U vorneq -d "$db" --schema-only --no-owner --no-privileges | sed -E '/^\\(un)?restrict /d' > "$out.schema"
  sql "$host" "$db" -At <<'SQL' > "$out.data"
SELECT format('SELECT %L, count(*), md5(coalesce(string_agg(to_jsonb(t)::text, chr(10) ORDER BY to_jsonb(t)::text COLLATE "C"), '''')) FROM %I.%I t;', schemaname||'.'||tablename, schemaname, tablename)
FROM pg_tables WHERE schemaname='public' ORDER BY tablename COLLATE "C";
\gexec
SQL
  sql "$host" "$db" -Atc "SELECT schemaname,sequencename,last_value FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename COLLATE \"C\"" > "$out.seq"
  sql "$host" "$db" -Atc "SELECT app,name FROM django_migrations ORDER BY app COLLATE \"C\",name COLLATE \"C\"" > "$out.migrations"
  sql "$host" "$db" -Atc "SELECT (SELECT count(*) FROM pg_tables WHERE schemaname='public'),(SELECT count(*) FROM information_schema.columns WHERE table_schema='public'),(SELECT count(*) FROM pg_constraint c JOIN pg_namespace n ON n.oid=c.connamespace WHERE n.nspname='public'),(SELECT count(*) FROM pg_indexes WHERE schemaname='public'),(SELECT count(*) FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND NOT t.tgisinternal), (SELECT count(*) FROM django_migrations)" > "$out.counts"
}
for role in app ledger; do
  if [ "$role" = app ]; then src=vorneq; dst=restore_app; else src=vorneq_ai_ledger; dst=restore_ledger; fi
  identity source "$src"
  identity dest "$dst"
  snapshot source "$src" "$tmp/$role.before"
  pg_dump -h source -U vorneq -d "$src" -Fd -f "$tmp/$role.dump"
  pg_restore -l "$tmp/$role.dump" > "$tmp/$role.toc"
  test -s "$tmp/$role.toc"
  tar -C "$tmp" -czf "$tmp/$role.tar.gz" "$role.dump"
  (cd "$tmp"; sha256sum "$role.tar.gz" > "$role.sha256"; sha256sum -c "$role.sha256")
  gzip -t "$tmp/$role.tar.gz"
  mkdir "$tmp/$role.readback"
  tar -C "$tmp/$role.readback" -xzf "$tmp/$role.tar.gz"
  pg_restore -h dest -U vorneq -d "$dst" --exit-on-error --single-transaction --no-owner --no-privileges "$tmp/$role.readback/$role.dump"
  snapshot dest "$dst" "$tmp/$role.after"
  for kind in schema data seq migrations counts; do
    cmp "$tmp/$role.before.$kind" "$tmp/$role.after.$kind"
    echo "R3_RESTORE_MATCH $role $kind PASS"
  done
  echo "R3_CATALOG_COUNTS $role $(cat "$tmp/$role.after.counts")"
done
test "$(sql dest restore_app -Atc "SELECT count(*) FROM auth_group WHERE name='R3_SYNTHETIC_RESTORE_PROBE'")" = 1
test "$(sql dest restore_ledger -Atc "SELECT count(*) FROM ai_ledger_budgetaccount WHERE model_id='synthetic-r3-model' AND emergency_stop AND total_allowance_micro=1000000 AND safety_reserve_micro=10000")" = 1
test "$(sql dest restore_ledger -Atc "SELECT count(*) FROM django_migrations WHERE app='ai_ledger' AND name='0003_provider_bound_ledger'")" = 0
test "$(sql dest restore_ledger -Atc "SELECT to_regclass('public.ai_ledger_providertariff') IS NULL AND to_regclass('public.ai_ledger_providerbudgetaccount') IS NULL AND to_regclass('public.ai_ledger_providerboundreservation') IS NULL")" = t
test "$(sql dest restore_app -Atc "SELECT to_regclass('public.ai_ledger_budgetaccount') IS NULL")" = t
test "$(sql dest restore_ledger -Atc "SELECT to_regclass('public.auth_group') IS NULL")" = t
echo "R3_SEEDS_ISOLATION_LEDGER_0003_HOLD PASS"
echo "R3_SYNTHETIC_DUAL_RESTORE_PASS; REAL_BACKUPS_NOT_TESTED; LIVE_RELEASE_HOLD=PRESERVED"
