\set ON_ERROR_STOP on
DO $$
BEGIN
 IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='r4_lab' AND nspowner <> 'r4_lab_owner'::regrole) THEN RAISE EXCEPTION 'SCHEMA_OWNER'; END IF;
 IF EXISTS (SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='r4_lab' AND c.relowner <> 'r4_lab_owner'::regrole) THEN RAISE EXCEPTION 'RELATION_OWNER'; END IF;
 IF EXISTS (SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='r4_lab' AND p.proowner <> CASE WHEN p.oid='r4_lab.database_identity()'::regprocedure THEN 'postgres'::regrole ELSE 'r4_lab_owner'::regrole END) THEN RAISE EXCEPTION 'FUNCTION_OWNER'; END IF;
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='r4_lab_owner' AND (rolcanlogin OR rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)) THEN RAISE EXCEPTION 'OWNER_ATTRIBUTES'; END IF;
 IF EXISTS (SELECT 1 FROM pg_roles a CROSS JOIN pg_roles b WHERE a.rolname IN ('r4_acl_actor','r4_lab_admitter','r4_lab_registrar') AND b.rolname IN ('pg_read_all_data','pg_write_all_data','pg_database_owner','r4_lab_owner') AND (pg_has_role(a.oid,b.oid,'SET') OR pg_has_role(a.oid,b.oid,'USAGE') OR pg_has_role(a.oid,b.oid,'MEMBER'))) THEN RAISE EXCEPTION 'PREDEFINED_OR_OWNER_MEMBERSHIP'; END IF;
END $$;
SELECT 'NF39_LIMITED_PREDEFINED_ROLE_PASS';
SELECT 'NF40_NF46_LIMITED_OWNERSHIP_PASS';
