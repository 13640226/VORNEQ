-- Disposable LAB only. Verifier credential is a trusted capability, not database cryptographic proof.
BEGIN;
CREATE ROLE lab_verifier_login LOGIN PASSWORD 'synthetic-verifier-only' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE EXECUTE ON FUNCTION lab_gate.consume_verified(bigint,text) FROM lab_gateway;
REVOKE USAGE ON SCHEMA lab_gate FROM lab_gateway;
GRANT USAGE ON SCHEMA lab_gate TO lab_verifier_login;
GRANT EXECUTE ON FUNCTION lab_gate.consume_verified(bigint,text) TO lab_verifier_login;
COMMIT;
