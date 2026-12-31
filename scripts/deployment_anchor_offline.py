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
