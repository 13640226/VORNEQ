#!/bin/bash
set -euo pipefail
# Disposable hosted LAB only. Bootstrap and behavioral sessions are separate.
test -z "$(docker port r4-db)"
admin() { docker exec -i r4-db psql -X -U postgres -d lab -v ON_ERROR_STOP=1 "$@"; }
act() { docker exec -i -e PGPASSWORD=r4-synthetic-acl-only r4-db psql -X -h 127.0.0.1 -U r4_acl_actor -d lab -v ON_ERROR_STOP=1 "$@"; }
admin <<'SQL'
CREATE ROLE r4_acl_actor LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD 'r4-synthetic-acl-only';
GRANT USAGE ON SCHEMA r4_lab TO r4_acl_actor;
CREATE ROLE r4_acl_intermediate NOLOGIN;
SQL
act <<'SQL'
DO $$ BEGIN
 IF session_user <> 'r4_acl_actor' OR current_user <> session_user OR EXISTS (SELECT 1 FROM pg_roles WHERE rolname=session_user AND (rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)) THEN RAISE EXCEPTION 'ACTOR_INVALID'; END IF;
 BEGIN
 PERFORM count(*) FROM r4_lab.receipt;
 RAISE EXCEPTION 'UNEXPECTED_READ';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
END $$;
SELECT 'NF45_LIMITED_REAL_LOGIN_PASS';
SQL
# PUBLIC negative control: deliberately unsafe function in disposable DB.
admin <<'SQL'
CREATE FUNCTION r4_lab.acl_probe() RETURNS integer LANGUAGE sql AS 'SELECT 42';
GRANT EXECUTE ON FUNCTION r4_lab.acl_probe() TO PUBLIC;
SQL
test "$(act -Atc 'SELECT r4_lab.acl_probe()')" = 42
admin -c 'REVOKE EXECUTE ON FUNCTION r4_lab.acl_probe() FROM PUBLIC'
act <<'SQL'
DO $$ BEGIN
 BEGIN
 PERFORM r4_lab.acl_probe();
 RAISE EXCEPTION 'UNEXPECTED_EXECUTE';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
END $$;
SELECT 'NF37_LIMITED_PUBLIC_CONTROL_PASS';
SQL
# Indirect SET membership positive and negative controls.
admin <<'SQL'
GRANT r4_lab_owner TO r4_acl_intermediate WITH SET TRUE;
GRANT r4_acl_intermediate TO r4_acl_actor WITH SET TRUE;
SQL
test "$(act -Atc 'SET ROLE r4_lab_owner; SELECT current_user' | tail -1)" = r4_lab_owner
admin -c 'REVOKE r4_acl_intermediate FROM r4_acl_actor'
act <<'SQL'
DO $$ BEGIN
 IF pg_has_role(session_user,'r4_lab_owner','SET') OR pg_has_role(session_user,'r4_lab_owner','USAGE') THEN RAISE EXCEPTION 'UNEXPECTED_MEMBERSHIP'; END IF;
 BEGIN
 EXECUTE 'SET ROLE r4_lab_owner';
 RAISE EXCEPTION 'UNEXPECTED_SET_ROLE';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
END $$;
SELECT 'NF38_LIMITED_INDIRECT_SET_PASS';
SQL
# ACL mutation: original catalog harness must fail on a PUBLIC EXECUTE mutation.
admin -c 'GRANT EXECUTE ON FUNCTION r4_lab.acl_probe() TO PUBLIC'
set +e
out=$(admin < labs/worker_release_r2a/r4/acl_catalog_lab.sql 2>&1)
rc=$?
set -e
test "$rc" -ne 0
grep -F 'NF-23_PUBLIC_EXECUTE' <<< "$out"
admin -c 'DROP FUNCTION r4_lab.acl_probe()'
admin < labs/worker_release_r2a/r4/acl_catalog_lab.sql
echo NF43_LIMITED_ACL_MUTATION_PASS
