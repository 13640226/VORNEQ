"""Synthetic checkpoint witness. Separate file, not separate administrative trust."""
from contextlib import closing
import hashlib
import json
import sqlite3
from scripts.deployment_reconciliation_offline import Denied

def digest(seq, prev, snapshot):
    return hashlib.sha256(json.dumps([seq,prev,snapshot],separators=(",",":"),ensure_ascii=True).encode()).hexdigest()

class Witness:
    def __init__(self,path,key):
        self.path,self.key=path,key
        with closing(sqlite3.connect(path)) as c, c:
            c.execute("CREATE TABLE IF NOT EXISTS checkpoints(seq INTEGER PRIMARY KEY, prev TEXT, snapshot TEXT, digest TEXT, signature BLOB)")
    def latest(self):
        with closing(sqlite3.connect(self.path)) as c, c:
            rows=c.execute("SELECT seq,prev,snapshot,digest,signature FROM checkpoints ORDER BY seq").fetchall()
        prev="0"*64
        for i,(seq,p,s,d,sig) in enumerate(rows,1):
            if seq!=i or p!=prev or d!=digest(seq,p,s):
                raise Denied("witness chain")
            self.key.public_key().verify(sig,bytes.fromhex(d))
            prev=d
        return rows[-1] if rows else None
    def append(self,snapshot,expected):
        c=sqlite3.connect(self.path,isolation_level=None)
        try:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            last=c.execute("SELECT seq,digest FROM checkpoints ORDER BY seq DESC LIMIT 1").fetchone()
            seq,prev=last or (0,"0"*64)
            if prev!=expected:
                raise Denied("witness CAS")
            d=digest(seq+1,prev,snapshot)
            c.execute("INSERT INTO checkpoints VALUES(?,?,?,?,?)",(seq+1,prev,snapshot,d,self.key.sign(bytes.fromhex(d))))
            c.commit()
            return d
        finally:
            c.close()

def snapshot(path):
    with closing(sqlite3.connect(path)) as c, c:
        c.execute("BEGIN")
        data=[c.execute("SELECT * FROM attempts ORDER BY id").fetchall(),c.execute("SELECT * FROM revoked ORDER BY id").fetchall()]
    return hashlib.sha256(json.dumps(data,separators=(",",":")).encode()).hexdigest()

def verify_snapshot(path,witness):
    last=witness.latest()
    if not last or last[2]!=snapshot(path):
        raise Denied("missing or divergent checkpoint")
