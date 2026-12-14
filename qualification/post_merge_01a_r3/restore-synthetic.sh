#!/usr/bin/env bash
set -euo pipefail
test "$(id -u)" != 0
export LC_ALL=C
if (exec 3<>/dev/tcp/github.com/443) 2>/dev/null; then exit 1; fi
echo "R3_RESTORE_EGRESS_BLOCKED PASS"
normalizer=/src/qualification/post_merge_01a_r3/normalize-check-casts.awk
old="    CONSTRAINT ai_msg_role_valid CHECK (((role)::text = ANY ((ARRAY['user'::character varying, 'assistant'::character varying])::text[])))"
new="    CONSTRAINT ai_msg_role_valid CHECK (((role)::text = ANY (ARRAY[('user'::character varying)::text, ('assistant'::character varying)::text])))"
norm() { printf '%s\n' "$1" | awk -f "$normalizer"; }
test "$(norm "$old")" = "$(norm "$new")"
test "$(norm "$old")" != "$(norm "${new/assistant/other}")"
unknown="${new/ai_msg_role_valid/unknown_constraint}"
test "$(norm "$unknown")" = "$unknown"
test "$(norm "$new")" != "$(norm "${new/ANY/ALL}")"
echo "R3_NORMALIZER_POSITIVE_NEGATIVE PASS"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
sql() { psql -X -v ON_ERROR_STOP=1 -h "$1" -U vorneq -d "$2" "${@:3}"; }
identity() {
  test "$(sql "$1" "$2" -Atc "SELECT current_database() || '|' || current_user || '|' || current_setting('server_version_num') || '|' || current_setting('fsync') || '|' || current_setting('synchronous_commit')")" = "$2|vorneq|180007|on|on"
}
# Preserve statement order inside each pg_dump object, but canonicalize the
# order of complete named object blocks. Preamble/footer remain compared too.
canonical_schema() {
  awk '
    function emit() { if (length(buf)) printf "%s%c",buf,0; buf="" }
    /^-- Name: .*; Type: .*; Schema: .*; Owner: / { emit() }
    /^-- PostgreSQL database dump complete$/ { emit() }
    { buf=buf $0 "\n" }
    END { emit() }
  ' "$1" | sort -z > "$2"
}
snapshot() {
  local host="$1" db="$2" out="$3"
  pg_dump -h "$host" -U vorneq -d "$db" --schema-only --no-owner --no-privileges | sed -E '/^\\(un)?restrict /d' > "$out.schema"
  awk -f /src/qualification/post_merge_01a_r3/normalize-check-casts.awk "$out.schema" > "$out.schema_normalized"
  canonical_schema "$out.schema_normalized" "$out.schema_objects"
  # Diagnostic only: a logical dump does not retain dropped-column slots.
  # The catalog comparison below preserves the rank of every visible column.
  sql "$host" "$db" -Atc "SELECT c.relname,a.attname,a.attnum,a.attisdropped FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f') AND a.attnum>0 ORDER BY c.relname COLLATE \"C\",a.attnum" > "$out.physical_columns"
  sql "$host" "$db" -At <<'SQL' > "$out.catalog_raw"
WITH objects AS (
  SELECT 'relation' AS kind, c.relname AS name,
    jsonb_build_array(c.relkind,c.relpersistence,c.relrowsecurity,c.relforcerowsecurity,c.relreplident,c.reloptions)::text AS definition
  FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','S','f')
  UNION ALL
  SELECT 'column', c.relname||'.'||a.attname,
    jsonb_build_array(row_number() OVER (PARTITION BY a.attrelid ORDER BY a.attnum),format_type(a.atttypid,a.atttypmod),a.attnotnull,a.attidentity,a.attgenerated,pg_get_expr(d.adbin,d.adrelid),coll.collname)::text
  FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace
  LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum
  LEFT JOIN pg_collation coll ON coll.oid=a.attcollation
  WHERE n.nspname='public' AND c.relkind IN ('r','p','v','m','f') AND a.attnum>0 AND NOT a.attisdropped
  UNION ALL
  SELECT 'constraint',c.relname||'.'||k.conname,jsonb_build_array(pg_get_constraintdef(k.oid),k.convalidated,k.conenforced,k.condeferrable,k.condeferred)::text
  FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
  UNION ALL
  SELECT 'index',c.relname,jsonb_build_array(pg_get_indexdef(c.oid),i.indisvalid,i.indisready,i.indisunique,i.indisprimary)::text
  FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
  UNION ALL
  SELECT 'trigger',c.relname||'.'||t.tgname,jsonb_build_array(pg_get_triggerdef(t.oid),t.tgenabled)::text
  FROM pg_trigger t JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND NOT t.tgisinternal
  UNION ALL
  SELECT 'function',p.proname||'('||pg_get_function_identity_arguments(p.oid)||')',pg_get_functiondef(p.oid)
  FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.prokind IN ('f','p')
  UNION ALL
  SELECT 'sequence',sequencename,jsonb_build_array(data_type,start_value,min_value,max_value,increment_by,cycle,cache_size)::text
  FROM pg_sequences WHERE schemaname='public'
)
SELECT jsonb_build_array(kind,name,definition)::text FROM objects ORDER BY kind COLLATE "C",name COLLATE "C",definition COLLATE "C";
SQL
  awk -f /src/qualification/post_merge_01a_r3/normalize-check-casts.awk "$out.catalog_raw" > "$out.catalog"
  sql "$host" "$db" -At <<'SQL' > "$out.data"
SELECT format('SELECT %L, count(*), md5(coalesce(string_agg(to_jsonb(t)::text, chr(10) ORDER BY to_jsonb(t)::text COLLATE "C"), '''')) FROM %I.%I t;', schemaname||'.'||tablename, schemaname, tablename)
FROM pg_tables WHERE schemaname='public' ORDER BY tablename COLLATE "C";
\gexec
SQL
  sql "$host" "$db" -At <<'SQL' > "$out.seq"
SELECT format('SELECT %L,last_value,is_called FROM %I.%I;',schemaname||'.'||sequencename,schemaname,sequencename)
FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename COLLATE "C";
\gexec
SQL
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
  if ! cmp -s "$tmp/$role.before.schema" "$tmp/$role.after.schema"; then
    echo "R3_RAW_SCHEMA_DIFFERENCE $role (synthetic only)"
    diff -u "$tmp/$role.before.schema" "$tmp/$role.after.schema" | head -160 || true
  fi
  if ! cmp -s "$tmp/$role.before.physical_columns" "$tmp/$role.after.physical_columns"; then
    echo "R3_PHYSICAL_COLUMN_SLOT_DIFFERENCE $role"
    diff -u "$tmp/$role.before.physical_columns" "$tmp/$role.after.physical_columns" | head -100 || true
  fi
  for kind in schema_objects catalog data seq migrations counts; do
    if ! cmp "$tmp/$role.before.$kind" "$tmp/$role.after.$kind"; then
      if [ "$kind" != schema_objects ]; then diff -u "$tmp/$role.before.$kind" "$tmp/$role.after.$kind" | head -100 || true; fi
      echo "R3_RESTORE_MISMATCH $role $kind"
      exit 1
    fi
    echo "R3_RESTORE_MATCH $role $kind PASS"
  done
  echo "R3_CATALOG_COUNTS $role $(cat "$tmp/$role.after.counts")"
  sql source "$src" -f /src/qualification/post_merge_01a_r3/native-check-probes.sql
  sql dest "$dst" -f /src/qualification/post_merge_01a_r3/native-check-probes.sql
  snapshot source "$src" "$tmp/$role.source_postprobe"
  snapshot dest "$dst" "$tmp/$role.postprobe"
  for kind in schema_objects catalog data seq migrations counts; do
    cmp "$tmp/$role.before.$kind" "$tmp/$role.source_postprobe.$kind"
    cmp "$tmp/$role.after.$kind" "$tmp/$role.postprobe.$kind"
  done
  echo "R3_PROBE_ROLLBACK $role PASS"
done
test "$(sql dest restore_app -Atc "SELECT count(*) FROM auth_group WHERE name='R3_SYNTHETIC_RESTORE_PROBE'")" = 1
test "$(sql dest restore_ledger -Atc "SELECT count(*) FROM ai_ledger_budgetaccount WHERE model_id='synthetic-r3-model' AND emergency_stop AND total_allowance_micro=1000000 AND safety_reserve_micro=10000")" = 1
test "$(sql dest restore_ledger -Atc "SELECT count(*) FROM django_migrations WHERE app='ai_ledger' AND name='0003_provider_bound_ledger'")" = 0
test "$(sql dest restore_ledger -Atc "SELECT to_regclass('public.ai_ledger_providertariff') IS NULL AND to_regclass('public.ai_ledger_providerbudgetaccount') IS NULL AND to_regclass('public.ai_ledger_providerboundreservation') IS NULL")" = t
test "$(sql dest restore_app -Atc "SELECT to_regclass('public.ai_ledger_budgetaccount') IS NULL")" = t
test "$(sql dest restore_ledger -Atc "SELECT to_regclass('public.auth_group') IS NULL")" = t
echo "R3_SEEDS_ISOLATION_LEDGER_0003_HOLD PASS"
echo "R3_SYNTHETIC_DUAL_RESTORE_PASS; REAL_BACKUPS_NOT_TESTED; LIVE_RELEASE_HOLD=PRESERVED"
