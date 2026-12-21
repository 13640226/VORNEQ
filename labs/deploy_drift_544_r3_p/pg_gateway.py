"""Synthetic trusted gateway adapter. Database login remains a trusted capability."""
import psycopg
from authority import admit

class Gateway:
    def __init__(self, dsn, authority, witnesses, epoch):
        self._dsn=dsn
        self._authority=authority
        self._witnesses=dict(witnesses)
        self._epoch=epoch

    def execute(self,payload,signature,votes,generation,nonce):
        try:
            if not admit(payload,signature,self._authority,self._witnesses,votes,
                         self._epoch,generation,nonce):
                return "DENIED"
            with psycopg.connect(self._dsn,autocommit=True) as c:
                result=c.execute("SELECT lab_gate.consume_verified(%s,%s)",
                                 (generation,nonce)).fetchone()
                return "ACCEPTED" if result==(True,) else "DENIED"
        except (psycopg.Error,OSError):
            # A lost reply can follow a committed transaction. Never retry here.
            return "UNKNOWN_QUARANTINE"
        except (TypeError,ValueError,AttributeError):
            return "DENIED"
