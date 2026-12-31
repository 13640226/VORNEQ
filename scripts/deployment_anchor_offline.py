"""Synthetic local anchor (W-03). Separate file, NOT an external rollback-resistant service.

It detects rollback of the journal and witness together only while this file itself
has not been rolled back. Locally it is not independent, so this remains NOT_QUALIFIED.
"""
import json
import os
import tempfile
from scripts.deployment_reconciliation_offline import Denied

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
            or type(data["seq"]) is not int or type(data["digest"]) is not str):
            raise Denied("anchor malformed")
        return data["seq"], data["digest"]

    def publish(self, seq, digest):
        # Monotonic: a lower sequence or a different digest at the same sequence is refused.
        current = self.read()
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
    seq, digest = current
    if seq == head[0]:
        if digest == head[3]:
            return "CURRENT"
        raise Denied("fork: anchor disagrees with witness head")
    if head[0] == seq + 1:
        base = witness.row_at(seq)
        if base is None or base[3] != digest or head[1] != digest:
            raise Denied("head does not chain from anchor")
        anchor.publish(head[0], head[3])
        return "CAUGHT_UP"
    raise Denied("gap larger than one checkpoint: manual investigation")
