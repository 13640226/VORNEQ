-- Synthetic disposable database only. Not a cryptographic verifier.
BEGIN;
CREATE ROLE lab_authority NOLOGIN;
CREATE ROLE lab_gateway NOLOGIN;
CREATE ROLE lab_client NOLOGIN;
CREATE SCHEMA lab_gate AUTHORIZATION lab_authority;
SET ROLE lab_authority;
CREATE TABLE lab_gate.state (singleton boolean PRIMARY KEY CHECK(singleton), generation bigint NOT NULL CHECK(generation>0), held boolean NOT NULL);
INSERT INTO lab_gate.state VALUES(true,1,true);
CREATE TABLE lab_gate.consumed(nonce text PRIMARY KEY, generation bigint NOT NULL);
CREATE FUNCTION lab_gate.consume_verified(g bigint,n text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE s lab_gate.state%ROWTYPE;
BEGIN
 SELECT * INTO STRICT s FROM lab_gate.state WHERE singleton FOR UPDATE;
 IF s.held OR s.generation IS DISTINCT FROM g OR n IS NULL OR n='' THEN RETURN false; END IF;
 INSERT INTO lab_gate.consumed VALUES(n,g) ON CONFLICT DO NOTHING;
 RETURN FOUND;
END $$;
REVOKE ALL ON FUNCTION lab_gate.consume_verified(bigint,text) FROM PUBLIC;
REVOKE ALL ON SCHEMA lab_gate FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA lab_gate FROM PUBLIC,lab_client,lab_gateway;
GRANT USAGE ON SCHEMA lab_gate TO lab_gateway;
GRANT EXECUTE ON FUNCTION lab_gate.consume_verified(bigint,text) TO lab_gateway;
RESET ROLE;
COMMIT;
