-- Disposable structural LAB only. No operational authority or dispatch.
BEGIN;
DO $$ BEGIN
 IF current_setting('server_version_num')::integer <> 180007
 OR current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes'
 THEN RAISE EXCEPTION 'R4_DISPOSABLE_ONLY'; END IF;
END $$;
CREATE ROLE r4_lab_admitter NOLOGIN;
CREATE FUNCTION r4_lab.admit(p_auth text,p_op uuid,p_epoch uuid,p_service text,p_environment text)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
DECLARE
 b r4_lab.barrier%ROWTYPE;
 a r4_lab.authorization%ROWTYPE;
 g bigint;
 prev text;
 payload jsonb;
 digest text;
BEGIN
 IF current_setting('vorneq.r4_disposable',true) IS DISTINCT FROM 'yes'
 OR current_setting('transaction_isolation') <> 'read committed'
 OR p_environment IS DISTINCT FROM 'lab' THEN RAISE EXCEPTION 'R4_ADMISSION_HOLD'; END IF;
 SELECT * INTO STRICT b FROM r4_lab.barrier
 WHERE epoch=p_epoch AND service=p_service AND environment=p_environment FOR UPDATE;
 SELECT * INTO STRICT a FROM r4_lab.authorization WHERE auth_id=p_auth FOR UPDATE;
 IF b.state NOT IN ('FREE','RELEASED')
 OR a.operation_id IS DISTINCT FROM p_op OR a.epoch IS DISTINCT FROM p_epoch
 OR a.service IS DISTINCT FROM p_service OR a.environment IS DISTINCT FROM p_environment
 OR a.attempt_xid IS DISTINCT FROM pg_current_xact_id()
 OR a.issued_at > clock_timestamp() OR a.expires_at <= clock_timestamp()
 OR EXISTS(SELECT 1 FROM r4_lab.consumption WHERE auth_id=p_auth)
 THEN RAISE EXCEPTION 'R4_ADMISSION_HOLD'; END IF;
 -- Prototype intentionally has no release function; RELEASED is not reachable by runtime.
 g := b.generation+1;
 INSERT INTO r4_lab.consumption VALUES(p_auth,p_op,p_epoch,p_service,p_environment,g);
 UPDATE r4_lab.barrier SET generation=g,state='HELD',operation_id=p_op
 WHERE epoch=p_epoch AND service=p_service AND environment=p_environment;
 -- Global receipt serialization; lock order barrier -> authorization -> receipt.
 LOCK TABLE r4_lab.receipt IN SHARE ROW EXCLUSIVE MODE;
 SELECT receipt_hash INTO prev FROM r4_lab.receipt ORDER BY sequence DESC LIMIT 1;
 prev := coalesce(prev,repeat('0',64));
 payload := jsonb_build_object('version',1,'event','ADMITTED','auth',p_auth,
 'operation',p_op,'epoch',p_epoch,'service',p_service,'environment',p_environment,
 'generation',g,'candidate',a.candidate,'comment',a.comment_id,'xid',a.attempt_xid::text,
 'database_identity',a.database_identity,'evidence',a.evidence_digest,'witness',a.witness_digest,
 'issued_at',extract(epoch from a.issued_at),'expires_at',extract(epoch from a.expires_at),
 'previous_hash',prev);
 digest := encode(sha256(convert_to(payload::text,'UTF8')),'hex');
 INSERT INTO r4_lab.receipt(operation_id,event_type,canonical_version,previous_hash,receipt_hash,body)
 VALUES(p_op,'ADMITTED',1,prev,digest,payload);
 RETURN g;
END $$;
REVOKE ALL ON FUNCTION r4_lab.admit(text,uuid,uuid,text,text) FROM PUBLIC;
GRANT USAGE ON SCHEMA r4_lab TO r4_lab_admitter;
GRANT EXECUTE ON FUNCTION r4_lab.admit(text,uuid,uuid,text,text) TO r4_lab_admitter;
REVOKE ALL ON ALL TABLES IN SCHEMA r4_lab FROM r4_lab_admitter;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA r4_lab FROM r4_lab_admitter;
-- Remaining blockers: authenticated registration/revocation, verified database identity,
-- dedicated non-superuser function owner, independent canonical hash verification,
-- append-only enforcement, bounded lock tests, release and crash recovery.
-- No login role membership is granted here.
COMMIT;
