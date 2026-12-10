"""Bounded private temporary staging for a single artifact.

The database transaction is the sole durable publication boundary. A sealed
handle retains a process-local admission lease until closed (including HTTP
response lifetime). Cross-process/job concurrency is qualified separately.
"""
import hashlib
import tempfile
import threading

CHUNK_BYTES = 1024 * 1024
MAX_PRIVATE_STAGES = 2
_slots = threading.BoundedSemaphore(MAX_PRIVATE_STAGES)

class StageLimit(ValueError):
    pass

class StageBusy(Exception):
    pass

class _LeasedFile:
    def __init__(self, file):
        self._file = file
        self._released = False
        self._lock = threading.Lock()

    def __getattr__(self, name):
        return getattr(self._file, name)

    def close(self):
        with self._lock:
            if not self._released:
                try:
                    self._file.close()
                finally:
                    self._released = True
                    _slots.release()

class PrivateStage:
    def __init__(self, limit):
        if type(limit) is not int or limit <= 0 or limit > 64 * CHUNK_BYTES:
            raise StageLimit("invalid artifact stage limit")
        if not _slots.acquire(blocking=False):
            raise StageBusy("private artifact staging busy")
        try:
            self._file = _LeasedFile(tempfile.TemporaryFile(mode="w+b"))
        except BaseException:
            _slots.release()
            raise
        self.limit = limit
        self.size = 0
        self._hash = hashlib.sha256()
        self._sealed = False
        self._failed = False

    def write(self, data):
        if self._sealed or self._failed:
            raise OSError("invalid stage write")
        try:
            if type(data) is not bytes:
                raise OSError("invalid stage write")
            if self.size + len(data) > self.limit:
                raise StageLimit("artifact too large")
            n = self._file.write(data)
            if n != len(data):
                raise OSError("artifact stage short write")
            self._hash.update(data)
            self.size += n
            return n
        except BaseException:
            self._failed = True
            raise

    def seal(self, expected_size=None, expected_digest=None):
        if self._sealed or self._failed or not self.size:
            raise OSError("invalid stage seal")
        try:
            self._file.flush()
            self._file.seek(0)
            h = hashlib.sha256()
            size = 0
            while chunk := self._file.read(CHUNK_BYTES):
                size += len(chunk)
                if size > self.limit:
                    raise StageLimit("artifact too large")
                h.update(chunk)
            digest = h.hexdigest()
            if size != self.size or digest != self._hash.hexdigest():
                raise OSError("artifact stage readback mismatch")
            if expected_size is not None and size != expected_size:
                raise OSError("artifact size mismatch")
            if expected_digest is not None and digest != expected_digest:
                raise OSError("artifact digest mismatch")
            self._file.seek(0)
            self._sealed = True
            return size, digest
        except BaseException:
            self._failed = True
            raise

    def detach(self):
        if not self._sealed or self._file is None:
            raise OSError("stage not sealed")
        f, self._file = self._file, None
        return f

    def close(self):
        if self._file is not None:
            self._file.close()
            self._file = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
