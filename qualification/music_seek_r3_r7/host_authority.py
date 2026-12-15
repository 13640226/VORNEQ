"""R7 LAB only: canonical same-host slots and Python-fork-safe leases.

Trust boundary: one pre-provisioned private local directory, fixed slot inodes,
one independently approved manifest digest, no live reconfiguration/unlink,
no hostile same-UID process. This is not a fleet-wide or product authority.
"""
import errno
import hashlib
import hmac
import os
import re
import stat
from pathlib import Path
from threading import Lock


class HostBusy(Exception):
    pass


class ConfigMismatch(ValueError):
    pass


_guard = Lock()
_leases = set()


def _before_fork():
    _guard.acquire()


def _after_parent():
    _guard.release()


def _after_child():
    # Close only the inherited copy: never LOCK_UN the parent's open file
    # description. No application callback or database operation in this hook.
    for lease in tuple(_leases):
        fd, lease.fd = lease.fd, None
        if fd is not None:
            os.close(fd)
    _leases.clear()
    _guard.release()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(before=_before_fork, after_in_parent=_after_parent,
                        after_in_child=_after_child)


class HostLease:
    def __init__(self, fd):
        self.fd = fd

    def close(self):
        with _guard:
            if self.fd is not None:
                fd, self.fd = self.fd, None
                try:
                    os.close(fd)
                finally:
                    _leases.discard(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def canonical_manifest(slots, slot_bytes):
    if type(slots) is not int or not 1 <= slots <= 64:
        raise ConfigMismatch("invalid slot count")
    if type(slot_bytes) is not int or not 45 <= slot_bytes <= 64 * 1024 * 1024:
        raise ConfigMismatch("invalid slot size")
    return f"VORNEQ-HOST-SLOTS-1\nslots={slots}\nslot_bytes={slot_bytes}\n".encode("ascii")


def _check_file(fd, mode):
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != mode):
        raise PermissionError("invalid provisioned authority file")
    return info


def _configuration(directory, expected_sha256):
    if not isinstance(expected_sha256, str) or not re.fullmatch("[0-9a-f]{64}", expected_sha256):
        raise ConfigMismatch("approved canonical manifest digest required")
    fd = os.open("authority.conf", os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                 dir_fd=directory)
    try:
        info = _check_file(fd, 0o400)
        if not 1 <= info.st_size <= 256:
            raise ConfigMismatch("manifest size invalid")
        with os.fdopen(os.dup(fd), "rb") as stream:
            raw = stream.read(257)
        if len(raw) != info.st_size:
            raise ConfigMismatch("manifest changed")
    finally:
        os.close(fd)
    if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), expected_sha256):
        raise ConfigMismatch("manifest digest mismatch")
    match = re.fullmatch(rb"VORNEQ-HOST-SLOTS-1\nslots=([0-9]{1,2})\nslot_bytes=([0-9]{2,8})\n", raw)
    if not match:
        raise ConfigMismatch("manifest syntax invalid")
    slots, slot_bytes = map(int, match.groups())
    if raw != canonical_manifest(slots, slot_bytes):
        raise ConfigMismatch("noncanonical manifest")
    return slots, slot_bytes


def acquire(root, expected_sha256, size):
    import fcntl
    if not hasattr(os, "register_at_fork"):
        raise RuntimeError("fork hooks required")
    if not Path(root).is_absolute():
        raise ValueError("absolute lab directory required")
    # Serialize fd creation, publication and closure against Python os.fork().
    with _guard:
        directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(directory)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise PermissionError("private owner-only lab directory required")
            slots, slot_bytes = _configuration(directory, expected_sha256)
            if type(size) is not int or not 45 <= size <= slot_bytes:
                raise ValueError("invalid snapshot charge")
            for index in range(slots):
                fd = os.open(f"slot-{index}", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC,
                             dir_fd=directory)
                try:
                    _check_file(fd, 0o600)
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as exc:
                    os.close(fd)
                    if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                        continue
                    raise
                except BaseException:
                    os.close(fd)
                    raise
                try:
                    lease = HostLease(fd)
                    _leases.add(lease)
                    return lease
                except BaseException:
                    os.close(fd)
                    raise
            raise HostBusy("host slots exhausted")
        finally:
            os.close(directory)
