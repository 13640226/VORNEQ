"""Synthetic local anchor (W-03). Separate file, NOT an external rollback-resistant service.

It detects rollback of the journal and witness together only while this file itself
has not been rolled back. Locally it is not independent, so this remains NOT_QUALIFIED.
"""
from contextlib import closing, contextmanager
import json
import os
import re
import sqlite3
import tempfile
from scripts.deployment_reconciliation_offline import Denied

_DIGEST_RE = re.compile(r"[0-9a-f]{64}")

def alignment(anchored, head, row_at):
    """The single A03 rule for reads, checkpoints, dispatch, reconciliation and recovery.

    Returns EMPTY, CURRENT or LAG_ONE. LAG_ONE is the crash window between a witness commit and
    its anchor publication: it may be read and repaired by catch_up(), but authorizes nothing.
    Everything else is refused.
    """
    if anchored is None:
        if head is None:
            return "EMPTY"
        raise Denied("anchor missing")
    seq, digest = anchored
    if head is None or head[0] < seq:
        raise Denied("rollback detected by anchor")
    if head[0] == seq:
        if head[3] != digest:
            raise Denied("fork detected by anchor")
        return "CURRENT"
    if head[0] > seq + 1:
        raise Denied("gap larger than one checkpoint: manual investigation")
    base = row_at(seq)
    if base is None or base[3] != digest or head[1] != digest:
        raise Denied("head does not chain from anchor")
    return "LAG_ONE"

class Anchor:
    def __init__(self, path):
        self.path = path

    def read(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as e:
            raise Denied("anchor unreadable") from e
        if (type(data) is not dict or set(data) != {"seq", "digest"}
            or type(data["seq"]) is not int or data["seq"] < 1
            or type(data["digest"]) is not str or not _DIGEST_RE.fullmatch(data["digest"])):
            raise Denied("anchor malformed")
        return data["seq"], data["digest"]

    @contextmanager
    def _exclusive(self):
        # Serializes check and replace across processes. SQLite releases the lock if a holder dies.
        try:
            with closing(sqlite3.connect(str(self.path) + ".lock", isolation_level=None, timeout=10)) as c:
                c.execute("BEGIN EXCLUSIVE")
                yield
        except sqlite3.Error as e:
            raise Denied("anchor lock unavailable") from e

    def publish(self, seq, digest):
        if type(seq) is not int or type(digest) is not str or not _DIGEST_RE.fullmatch(digest):
            raise Denied("anchor malformed")
        with self._exclusive():
            self._publish(seq, digest)

    def _publish(self, seq, digest):
        # Monotonic: a lower sequence or a different digest at the same sequence is refused, and
        # A03: so is skipping a checkpoint, which would hide a gap from every later reader.
        current = self.read()
        if seq > (current[0] if current else 0) + 1:
            raise Denied("anchor gap refused")
        if current is not None:
            if seq < current[0]:
                raise Denied("anchor rollback refused")
            if seq == current[0] and digest != current[1]:
                raise Denied("anchor fork refused")
            if current == (seq, digest):
                return
        directory = os.path.dirname(os.path.abspath(self.path))
        fd, tmp = tempfile.mkstemp(dir=directory, prefix=".anchor-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({"seq": seq, "digest": digest}, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

def catch_up(anchor, witness, *, operator_ack=False):
    """Recovery after a crash between a witness commit and the anchor publish.

    Automatic only for the safe case: the anchor trails the witness head by exactly one
    checkpoint and that checkpoint chains from the anchored digest. A missing anchor is
    indistinguishable from deletion, so it requires explicit operator acknowledgement and is
    limited to a single checkpoint. Everything else is refused for manual investigation.
    Synthetic procedure, not an operational runbook; NOT_QUALIFIED.
    """
    head = witness.latest()
    if head is None:
        raise Denied("nothing to anchor")
    current = anchor.read()
    if current is None:
        if not operator_ack:
            raise Denied("anchor missing: operator acknowledgement required")
        if head[0] != 1:
            raise Denied("anchor missing with several checkpoints: manual investigation")
        anchor.publish(head[0], head[3])
        return "PUBLISHED_BY_OPERATOR"
    if alignment(current, head, witness.row_at) == "CURRENT":
        return "CURRENT"
    anchor.publish(head[0], head[3])
    return "CAUGHT_UP"
