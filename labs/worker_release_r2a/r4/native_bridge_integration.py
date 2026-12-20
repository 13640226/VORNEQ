"""Disposable CI only. No operational grants or external authority claim."""
import uuid
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
import psycopg2
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature
import json
from bridge_v2_lab import register_lab

def connect(user, password):
    return psycopg2.connect(host="r4-db", dbname="lab", user=user, password=password,
                            options="-c vorneq.r4_disposable=yes -c statement_timeout=10000 -c lock_timeout=3000", connect_timeout=5)

def main():
    admin=connect("postgres","r4-disposable-only")
    epoch, incarnation = str(uuid.uuid4()), str(uuid.uuid4())
    with admin.cursor() as c:
        c.execute("SELECT current_setting('server_version_num'), r4_lab.database_identity()")
        version, identity=c.fetchone()
        assert version=="180007"
        c.execute("CREATE ROLE r4_native_bridge LOGIN PASSWORD 'synthetic-bridge-only' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS")
        c.execute("GRANT USAGE ON SCHEMA r4_lab TO r4_native_bridge")
        c.execute("GRANT EXECUTE ON FUNCTION r4_lab.register_fenced(r4_lab.authorization,uuid,bigint) TO r4_native_bridge")
        c.execute("INSERT INTO r4_lab.identity_fence VALUES(true,%s,%s,%s,1)",(identity,epoch,incarnation))
        c.execute("INSERT INTO r4_lab.barrier(epoch,service,environment) VALUES(%s,'image-worker','lab')",(epoch,))
    admin.commit()
    attempt=connect("r4_native_bridge","synthetic-bridge-only")
    registrar=connect("r4_native_bridge","synthetic-bridge-only")
    try:
        with attempt.cursor() as c:
            c.execute("SELECT pg_current_xact_id()::text, current_user, session_user")
            xid, current, session=c.fetchone()
            assert current==session=="r4_native_bridge"
        now=datetime.now(timezone.utc)
        fmt=lambda d:d.strftime("%Y-%m-%dT%H:%M:%SZ")
        p=dict(domain="VORNEQ-R4-LAB-REGISTRATION-V2",auth_id="native-1",comment_id=101,operation_id=str(uuid.uuid4()),epoch=epoch,service="image-worker",environment="lab",candidate="a"*40,evidence_digest="b"*64,witness_digest="c"*64,attempt_xid=xid,database_identity=identity,issued_at=fmt(now-timedelta(seconds=5)),expires_at=fmt(now+timedelta(minutes=5)),key_id="synthetic",incarnation=incarnation,checkpoint=1)
        key=Ed25519PrivateKey.generate()
        sig=key.sign(json.dumps(p,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii"))
        authority=SimpleNamespace(read_current_identity=lambda:SimpleNamespace(database_identity=identity,epoch=epoch,incarnation=incarnation,checkpoint=1))
        def register(signature, expected):
            return register_lab(p,signature,{"synthetic":key.public_key()},expected,attempt=attempt,registrar=registrar,authority=authority)
        try:
            register(bytes(64),p)
        except InvalidSignature:
            print("R1_INVALID_SIGNATURE_DENIED")
        else:
            raise AssertionError("forgery accepted")
        try:
            register(sig,dict(p,attempt_xid="1"))
        except ValueError as e:
            assert str(e)=="R4_ATTEMPT_XID"
            print("R1_WRONG_XID_DENIED")
        else:
            raise AssertionError("wrong xid accepted")
        register(sig,p)
        registrar.commit()
        with admin.cursor() as c:
            c.execute("SELECT attempt_xid::text FROM r4_lab.authorization WHERE auth_id='native-1'")
            assert c.fetchall()==[(xid,)]
        print("R1_LIMITED_SIGNED_REGISTRATION_PASS")
        try:
            register(sig,p)
        except psycopg2.errors.UniqueViolation:
            registrar.rollback()
            print("R1_DUPLICATE_REGISTRATION_DENIED")
        else:
            raise AssertionError("replay accepted")
    finally:
        registrar.close()
        attempt.close()
        admin.close()

if __name__=="__main__":
    main()
