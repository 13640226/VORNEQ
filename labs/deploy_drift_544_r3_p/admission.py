"""Synthetic integration; not an OS privilege boundary or hardware root."""
import sqlite3
from authority import admit

class Admission:
    def __init__(self,store,authority,witnesses,epoch):
        self._store=store
        self._authority=authority
        self._witnesses=dict(witnesses)
        self._epoch=epoch
    def execute(self,payload,signature,votes,expected_generation,expected_nonce):
        try:
            if not admit(payload,signature,self._authority,self._witnesses,votes,
                         self._epoch,expected_generation,expected_nonce):
                return False
            # Store rechecks epoch and generation under its write transaction.
            return self._store._consume_verified(self._epoch,expected_generation,expected_nonce)
        except (sqlite3.Error,TypeError,ValueError,AttributeError):
            return False
