"""SQLite synthetic store; not a non-rollbackable hardware root."""
import sqlite3
from contextlib import closing

class Store:
    def __init__(self,path):
        self.path=path
    def initialize(self,epoch,generation):
        with closing(sqlite3.connect(self.path)) as c:
            c.execute("CREATE TABLE state(epoch TEXT NOT NULL, generation INTEGER NOT NULL)")
            c.execute("INSERT INTO state VALUES (?,?)",(epoch,generation))
            c.execute("CREATE TABLE consumed(nonce TEXT PRIMARY KEY)")
            c.commit()
    def consume(self,epoch,generation,nonce):
        raise PermissionError('Use Admission.execute')
    def _consume_verified(self,epoch,generation,nonce):
        with closing(sqlite3.connect(self.path)) as c:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            if c.execute("SELECT epoch,generation FROM state").fetchall()!=[(epoch,generation)]:
                return False
            try:
                c.execute("INSERT INTO consumed VALUES (?)",(nonce,))
            except sqlite3.IntegrityError:
                return False
            c.commit()
            return True
    def advance(self,epoch,expected):
        with closing(sqlite3.connect(self.path)) as c:
            c.execute("PRAGMA synchronous=FULL")
            c.execute("BEGIN IMMEDIATE")
            r=c.execute("UPDATE state SET generation=generation+1 WHERE epoch=? AND generation=?",(epoch,expected))
            if r.rowcount!=1:
                return False
            c.commit()
            return True
