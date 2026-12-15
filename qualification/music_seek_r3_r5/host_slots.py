"""LAB-only Linux same-host slot authority. Not wired to the product.

Every admitted snapshot is charged one fixed-size slot. All participating
workers must use the same private local filesystem directory and identical
configuration. Never unlink slot files while workers are alive.
"""
import errno
import os
import stat
from pathlib import Path


class HostBusy(Exception):
    pass


class HostLease:
    def __init__(self, fd):
        self.fd = fd

    def close(self):
        if self.fd is not None:
            fd, self.fd = self.fd, None
            os.close(fd)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def acquire(root, slots, slot_bytes, size):
    import fcntl
    if type(slots) is not int or not 1 <= slots <= 64:
        raise ValueError("invalid slot count")
    if type(slot_bytes) is not int or type(size) is not int or not 45 <= size <= slot_bytes:
        raise ValueError("invalid snapshot charge")
    if not Path(root).is_absolute():
        raise ValueError("absolute lab directory required")
    directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("private owner-only lab directory required")
        for index in range(slots):
            fd = os.open(f"slot-{index}", os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=directory)
            try:
                info = os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                        or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600):
                    raise PermissionError("invalid pre-created slot file")
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                os.close(fd)
                if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    continue
                raise
            except BaseException:
                os.close(fd)
                raise
            return HostLease(fd)
        raise HostBusy("host slots exhausted")
    finally:
        os.close(directory)
