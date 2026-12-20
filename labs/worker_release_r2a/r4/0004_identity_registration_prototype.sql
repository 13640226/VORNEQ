-- Synthetic disposable LAB. Registration remains disabled pending trusted bridge.
BEGIN;
DO $$ BEGIN
 IF current_setting('server_version_num')::integer <> 180007
 OR current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes'
 THEN RAISE EXCEPTION 'R4_DISPOSABLE_ONLY'; END IF;
END $$;
CREATE FUNCTION r4_lab.database_identity() RETURNS text
LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
 SELECT system_identifier::text || ':' || (SELECT oid::text FROM pg_database WHERE datname=current_database())
 FROM pg_control_system()
$$;
-- Narrow privileged readback wrapper; no arbitrary SQL or caller input.
REVOKE ALL ON FUNCTION r4_lab.database_identity() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION r4_lab.database_identity() TO r4_lab_owner;
CREATE FUNCTION r4_lab.register_verified(p r4_lab.authorization)
RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 IF current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes'
 OR current_setting('transaction_isolation') <> 'read committed'
 OR p.environment IS DISTINCT FROM 'lab'
 OR p.service IS DISTINCT FROM 'image-worker'
 OR p.database_identity IS DISTINCT FROM r4_lab.database_identity()
 OR p.attempt_xid IS NULL
 OR p.attempt_xid = pg_current_xact_id()
 OR pg_xact_status(p.attempt_xid) IS DISTINCT FROM 'in progress'
 OR p.issued_at IS NULL OR p.expires_at IS NULL
 OR p.issued_at > clock_timestamp() OR p.expires_at <= clock_timestamp()
 OR p.expires_at-p.issued_at > interval '30 minutes'
 THEN RAISE EXCEPTION 'R4_REGISTRATION_HOLD'; END IF;
 PERFORM 1 FROM r4_lab.barrier
 WHERE epoch=p.epoch AND service=p.service AND environment=p.environment FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'R4_UNKNOWN_BARRIER'; END IF;
 -- Revalidate after the potentially blocking barrier lock.
 IF p.issued_at > clock_timestamp() OR p.expires_at <= clock_timestamp()
 OR pg_xact_status(p.attempt_xid) IS DISTINCT FROM 'in progress'
 THEN RAISE EXCEPTION 'R4_REGISTRATION_HOLD'; END IF;
 -- Unique auth/comment/operation/XID constraints reject replay atomically.
 INSERT INTO r4_lab.authorization SELECT (p).*;
END $$;
ALTER FUNCTION r4_lab.register_verified(r4_lab.authorization) OWNER TO r4_lab_owner;
REVOKE ALL ON FUNCTION r4_lab.register_verified(r4_lab.authorization) FROM PUBLIC,r4_lab_registrar,r4_lab_admitter;
-- No runtime grants: SQL does not itself verify Ed25519; trusted bridge and
-- authenticated live XID association must be qualified before enabling.
-- System identifier + database OID is not clone/restore-resistant identity.
COMMIT;
