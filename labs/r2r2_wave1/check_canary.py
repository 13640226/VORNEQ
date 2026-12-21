
"""Disposable PostgreSQL canary only. No VORNEQ tables, grants or functions."""
import hashlib
import json
import os
import secrets
from pathlib import Path

import psycopg2
from psycopg2 import sql

ROLES = ('w1_registrar', 'w1_verifier', 'w1_coordinator', 'w1_runtime', 'w1_observer', 'w1_migrator')
OWNER = 'w1_owner'
FUNCS = {'w1_registrar': 'registrar_probe', 'w1_verifier': 'verifier_probe', 'w1_coordinator': 'coordinator_probe'}
PRIVILEGED = ('pg_read_all_data', 'pg_write_all_data', 'pg_database_owner', 'pg_execute_server_program', 'pg_read_server_files', 'pg_write_server_files', 'pg_signal_backend', OWNER)
SCOPE = json.loads(Path(__file__).with_name('scope.json').read_text())
RESULTS = []
CHECKS = []
CONNS = {}
PROVISION = []


def require(condition, label, observed=None):
    CHECKS.append({'check': label, 'observed': observed, 'pass': bool(condition)})
    if not condition:
        raise AssertionError(label)


def connect(role, password):
    # The only endpoint is the disposable internal Docker network in the LAB workflow.
    c = psycopg2.connect(host='w1-db', dbname='w1_canary', user=role, password=password, connect_timeout=5,
                         options='-c statement_timeout=5000 -c lock_timeout=1500')
    c.autocommit = True
    return c


def scalar(c, query, args=()):
    with c.cursor() as cur:
        cur.execute(query, args)
        return cur.fetchone()[0]


def rows(c, query, args=()):
    with c.cursor() as cur:
        cur.execute(query, args)
        return cur.fetchall()


def deny(c, role, query, label, expected='42501'):
    # Every negative command is rolled back, including an unexpected positive result.
    seen = 'UNEXPECTED_SUCCESS'
    with c.cursor() as cur:
        cur.execute('BEGIN')
        try:
            cur.execute(query)
        except psycopg2.Error as exc:
            seen = exc.pgcode
        finally:
            cur.execute('ROLLBACK')
    require(seen == expected, f'{role}:{label}', {'expected_sqlstate': expected, 'observed_sqlstate': seen})


def provision():
    if os.environ.get('W1_DISPOSABLE_CANARY') != 'yes':
        raise RuntimeError('Missing explicit disposable canary guard')
    pw = {r: secrets.token_urlsafe(24) for r in ROLES}
    with connect('postgres', os.environ['W1_SYNTHETIC_BOOTSTRAP_PASSWORD']) as admin:
        # Never connect to a user-supplied DSN. Fail before provisioning if wrong database or version.
        assert scalar(admin, 'SELECT current_database()') == 'w1_canary'
        assert scalar(admin, 'SHOW server_version_num') == '180007'
        assert rows(admin, "SELECT nspname FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname NOT IN ('information_schema','public')") == []
        PROVISION.append({'database': 'w1_canary', 'postgres_version_num': '180007', 'administrative_setup_only': True})
        with admin.cursor() as cur:
            cur.execute('CREATE ROLE w1_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS')
            for r in ROLES:
                cur.execute(sql.SQL('CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD %s').format(sql.Identifier(r)), (pw[r],))
            cur.execute('REVOKE ALL ON DATABASE w1_canary FROM PUBLIC')
            cur.execute('REVOKE ALL ON SCHEMA public FROM PUBLIC')
            for r in ROLES:
                cur.execute(sql.SQL('GRANT CONNECT ON DATABASE w1_canary TO {}').format(sql.Identifier(r)))
            cur.execute('CREATE SCHEMA w1_probe AUTHORIZATION w1_owner')
            cur.execute('CREATE SCHEMA w1_migration AUTHORIZATION w1_migrator')
            cur.execute('ALTER DEFAULT PRIVILEGES FOR ROLE w1_owner REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC')
            cur.execute('ALTER DEFAULT PRIVILEGES FOR ROLE w1_migrator REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC')
            for r in ROLES:
                cur.execute(sql.SQL('GRANT USAGE ON SCHEMA w1_probe, w1_migration TO {}').format(sql.Identifier(r)))
            cur.execute('CREATE TABLE w1_probe.canary (label text PRIMARY KEY)')
            cur.execute("INSERT INTO w1_probe.canary VALUES ('inert')")
            cur.execute('ALTER TABLE w1_probe.canary OWNER TO w1_owner')
            cur.execute('CREATE SEQUENCE w1_probe.inert_seq')
            cur.execute('ALTER SEQUENCE w1_probe.inert_seq OWNER TO w1_owner')
            cur.execute('GRANT SELECT ON w1_probe.canary TO w1_observer')
            for r, f in FUNCS.items():
                ident = sql.Identifier(f)
                cur.execute(sql.SQL("CREATE FUNCTION w1_probe.{}() RETURNS text LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, w1_probe, pg_temp AS 'SELECT ''inert''::text'").format(ident))
                cur.execute(sql.SQL('ALTER FUNCTION w1_probe.{}() OWNER TO w1_owner').format(ident))
                cur.execute(sql.SQL('REVOKE ALL ON FUNCTION w1_probe.{}() FROM PUBLIC').format(ident))
                cur.execute(sql.SQL('GRANT EXECUTE ON FUNCTION w1_probe.{}() TO {}').format(ident, sql.Identifier(r)))
    # Explicitly close the setup connection. No privileged test actor.
    admin.close()
    return pw


def meta():
    pids = set()
    for r, c in CONNS.items():
        identity = rows(c, 'SELECT session_user, current_user, pg_backend_pid(), rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls FROM pg_roles WHERE rolname=session_user')[0]
        require(identity[:2] == (r, r) and identity[3:] == (False,)*5, f'{r}:real-login-nonprivileged', identity)
        pids.add(identity[2])
    require(len(pids) == len(ROLES), 'separate-concurrent-backends', len(pids))
    o = CONNS['w1_observer']
    require(scalar(o, "SELECT NOT rolcanlogin AND NOT rolsuper FROM pg_roles WHERE rolname='w1_owner'"), 'owner-nologin', True)
    require(scalar(o, "SELECT current_database()='w1_canary' AND current_setting('server_version_num')='180007'"), 'isolated-database-version', 'w1_canary/180007')
    for setting in ('fsync','synchronous_commit','full_page_writes'):
        actual=scalar(o, 'SHOW '+setting)
        require(actual=='on', 'durability:'+setting, actual)


def ac01():
    for r, c in CONNS.items():
        require(rows(c, "SELECT has_database_privilege(current_user,'w1_canary','CONNECT'),has_database_privilege(current_user,'w1_canary','CREATE'),has_database_privilege(current_user,'w1_canary','TEMP'),has_schema_privilege(current_user,'w1_probe','USAGE'),has_schema_privilege(current_user,'w1_probe','CREATE')")[0] == (True,False,False,True,False), r+':db-schema-matrix')
        for p in ('SELECT','INSERT','UPDATE','DELETE','TRUNCATE','REFERENCES','TRIGGER','MAINTAIN'):
            actual=scalar(c, "SELECT has_table_privilege(current_user,'w1_probe.canary',%s)",(p,))
            require(actual == (p=='SELECT' and r=='w1_observer'), r+':table:'+p, actual)
        for p in ('SELECT','UPDATE','USAGE'):
            require(not scalar(c,"SELECT has_sequence_privilege(current_user,'w1_probe.inert_seq',%s)",(p,)),r+':seq:'+p)
        for allowed, f in FUNCS.items():
            actual=scalar(c,'SELECT has_function_privilege(current_user,%s,\'EXECUTE\')',(f'w1_probe.{f}()',))
            require(actual == (r==allowed), r+':function:'+f, actual)
            if r==allowed:
                require(scalar(c,'SELECT w1_probe.'+f+'()')=='inert',r+':positive-inert-probe','inert')
            else:
                deny(c,r,'SELECT w1_probe.'+f+'()', 'execute:'+f)
        if r=='w1_observer':
            require(rows(c,'SELECT label FROM w1_probe.canary')==[('inert',)],r+':positive-observer-read','inert')
        else:
            deny(c,r,'SELECT label FROM w1_probe.canary','read-canary')
        deny(c,r,"INSERT INTO w1_probe.canary VALUES ('unexpected')",'direct-insert')
        deny(c,r,"SELECT nextval('w1_probe.inert_seq')",'sequence-nextval')
    require(rows(CONNS['w1_observer'],'SELECT label FROM w1_probe.canary')==[('inert',)],'independent-unchanged-canary','inert')


def ac02():
    m=CONNS['w1_migrator']; o=CONNS['w1_observer']
    require(scalar(o,"SELECT to_regprocedure('w1_migration.commit_probe()') IS NULL"),'observer-before-migration-absent')
    require(scalar(o,"SELECT count(*)=0 FROM pg_default_acl d CROSS JOIN LATERAL aclexplode(d.defaclacl) a WHERE d.defaclrole IN ('w1_owner'::regrole,'w1_migrator'::regrole) AND d.defaclobjtype='f' AND a.grantee=0 AND a.privilege_type='EXECUTE'"),'no-public-execute-default')
    with m.cursor() as cur:
        cur.execute('BEGIN')
        try:
            cur.execute("CREATE FUNCTION w1_migration.commit_probe() RETURNS text LANGUAGE sql SET search_path = pg_catalog, pg_temp AS 'SELECT ''inert''::text'")
            for r in ROLES:
                if r != 'w1_migrator':
                    require(not scalar(m,"SELECT has_function_privilege(%s,'w1_migration.commit_probe()','EXECUTE')",(r,)),r+':precommit-default-deny')
            require(scalar(o,"SELECT to_regprocedure('w1_migration.commit_probe()') IS NULL"),'observer-uncommitted-absent')
            cur.execute('COMMIT')
        except BaseException:
            cur.execute('ROLLBACK')
            raise
    require(scalar(o,"SELECT to_regprocedure('w1_migration.commit_probe()') IS NOT NULL"),'observer-postcommit-exists')
    for r,c in CONNS.items():
        if r=='w1_migrator':
            require(scalar(c,'SELECT w1_migration.commit_probe()')=='inert',r+':own-inert-migration')
        else:
            deny(c,r,'SELECT w1_migration.commit_probe()','postcommit-default-deny')


def ac03():
    o=CONNS['w1_observer']
    require(rows(o,"SELECT n.nspname,pg_get_userbyid(n.nspowner) FROM pg_namespace n WHERE n.nspname IN ('w1_probe','w1_migration') ORDER BY 1")==[('w1_migration','w1_migrator'),('w1_probe','w1_owner')],'schema-ownership')
    found=rows(o,"SELECT p.proname, pg_get_userbyid(p.proowner), p.prosecdef, p.proconfig FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='w1_probe' ORDER BY 1")
    want=[(f,OWNER,True,['search_path=pg_catalog, w1_probe, pg_temp']) for f in sorted(FUNCS.values())]
    require(found==want,'exact-inert-function-owners-search-path-overloads',found)
    for r,c in CONNS.items():
        for target in PRIVILEGED + tuple(x for x in ROLES if x!=r):
            require(not scalar(c,"SELECT pg_has_role(current_user,%s,'MEMBER')",(target,)),r+':no-membership:'+target)
        require(scalar(c,"SELECT NOT EXISTS(SELECT 1 FROM pg_auth_members WHERE member=(SELECT oid FROM pg_roles WHERE rolname=current_user) AND admin_option)"),r+':no-admin-option')
        deny(c,r,'SET ROLE w1_owner','cannot-assume-owner')
        deny(c,r,'CREATE TABLE w1_probe.unexpected_table (x int)','cannot-create-in-protected-canary-schema')
    require(scalar(o,"SELECT to_regclass('w1_probe.unexpected_table') IS NULL"),'observer-no-unexpected-object')


def ac04():
    o=CONNS['w1_observer']
    require(scalar(o,"SELECT rolsuper FROM pg_roles WHERE rolname='postgres'"),'bootstrap-admin-outside-threat-model',True)
    require('not_covered' in SCOPE and 'Actual VORNEQ ACL' in SCOPE['not_covered'],'scope-limit-recorded',SCOPE['not_covered'])
    require(all(r!='postgres' and r!=OWNER for r in CONNS),'no-privileged-test-actor',list(CONNS))
    require(len(PROVISION)==1 and PROVISION[0]['administrative_setup_only'],'separate-provisioning-only',PROVISION)


def main():
    pw=provision()
    try:
        for r in ROLES:
            CONNS[r]=connect(r,pw[r])
        cases=(meta,ac01,ac02,ac03,ac04)
        passed=True
        for row, test in zip(SCOPE['rows'], cases, strict=True):
            CHECKS.clear()
            result={'id':row['id'],'alias':row['alias'],'design_row_sha256':row['accepted_design_row_sha256']}
            if not passed:
                result['status']='NOT_EXECUTED_AFTER_FAILURE'
            else:
                try:
                    test()
                    result['status']='LAB_CANARY_PASS'
                except Exception as exc:
                    result['status']='FAIL'; result['exception_type']=type(exc).__name__
                    result['sqlstate']=getattr(exc,'pgcode',None); passed=False
                result['checks']=list(CHECKS)
            RESULTS.append(result)
            print('W1_EVIDENCE '+json.dumps(result,ensure_ascii=True,sort_keys=True),flush=True)
        evidence={'candidate_sha':os.environ.get('GITHUB_SHA'),'run_id':os.environ.get('GITHUB_RUN_ID'),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT'),'scope':SCOPE,'provisioning':PROVISION,'results':RESULTS,'actual_authority_qualification':'NOT_QUALIFIED','release_gate':'NO_GO'}
        out=json.dumps(evidence,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode()
        print('W1_EVIDENCE_SHA256 '+hashlib.sha256(out).hexdigest(),flush=True)
        print('W1_CANONICAL_EVIDENCE '+out.decode(),flush=True)
        return 0 if passed else 1
    finally:
        for c in CONNS.values(): c.close()

if __name__=='__main__':
    raise SystemExit(main())
