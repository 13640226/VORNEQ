"""R7 LAB regressions; preserve the historical R5 tests unchanged."""
import hashlib
import os
import select
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.test import SimpleTestCase
from qualification.music_seek_r3_r7.host_authority import (
    acquire, canonical_manifest, ConfigMismatch, HostBusy,
)


@skipUnless(sys.platform == "linux", "Linux host authority only")
class CanonicalHostAuthorityTests(SimpleTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        os.chmod(self.root, 0o700)
        raw = canonical_manifest(2, 64)
        self.digest = hashlib.sha256(raw).hexdigest()
        manifest = self.root / "authority.conf"
        manifest.write_bytes(raw)
        manifest.chmod(0o400)
        for i in range(3):  # extra slot must never be admitted
            fd = os.open(self.root / f"slot-{i}", os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            os.close(fd)

    def lease(self):
        return acquire(str(self.root), self.digest, 52)

    def test_canonical_capacity_and_mismatched_pin(self):
        with self.lease(), self.lease():
            with self.assertRaises(HostBusy):
                self.lease()
            different = hashlib.sha256(canonical_manifest(3, 64)).hexdigest()
            with self.assertRaises(ConfigMismatch):
                acquire(str(self.root), different, 52)
        with self.lease():
            pass

    def test_manifest_mutation_rejected(self):
        path = self.root / "authority.conf"
        path.chmod(0o600)
        path.write_bytes(canonical_manifest(3, 64))
        path.chmod(0o400)
        with self.assertRaises(ConfigMismatch):
            self.lease()

    def test_independent_worker_crash_recovers(self):
        code = ("import sys; from qualification.music_seek_r3_r7.host_authority import acquire; "
                "a=acquire(sys.argv[1],sys.argv[2],52); "
                "print('ADMITTED',flush=True); sys.stdin.read(1); a.close()")
        proc = subprocess.Popen([sys.executable, "-c", code, str(self.root), self.digest],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        try:
            ready, _, _ = select.select([proc.stdout], [], [], 15)
            self.assertTrue(ready)
            self.assertEqual(proc.stdout.readline().strip(), "ADMITTED")
            with self.lease():
                with self.assertRaises(HostBusy):
                    self.lease()
                proc.kill()
                proc.wait(timeout=10)
                with self.lease():
                    pass
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.communicate(timeout=10)

    def test_fork_does_not_inherit_active_lease(self):
        # The child deliberately stays alive after the parent releases its lease.
        first, second = self.lease(), self.lease()
        r, w = os.pipe()
        ack_r, ack_w = os.pipe()
        pid = None
        try:
            pid = os.fork()
            if pid == 0:
                try:
                    os.close(w)
                    os.close(ack_r)
                    assert first.fd is None and second.fd is None
                    os.write(ack_w, b"1")
                    os.read(r, 1)
                    os._exit(0)
                except BaseException:
                    os._exit(2)
            os.close(r)
            r = None
            os.close(ack_w)
            ack_w = None
            ready, _, _ = select.select([ack_r], [], [], 10)
            self.assertTrue(ready, "child fork acknowledgement timeout")
            self.assertEqual(os.read(ack_r, 1), b"1")
            with self.assertRaises(HostBusy):
                self.lease()  # child must not unlock parent
            first.close()
            with self.lease():  # child still alive but no inherited lock
                with self.assertRaises(HostBusy):
                    self.lease()
        finally:
            first.close()
            second.close()
            for fd in (r, w, ack_r, ack_w):
                if fd is not None:
                    os.close(fd)
            if pid:
                # EOF lets the child exit; bounded wait then kill if needed.
                import time
                for _ in range(100):
                    done, status = os.waitpid(pid, os.WNOHANG)
                    if done:
                        self.assertEqual(status, 0)
                        break
                    time.sleep(0.05)
                else:
                    os.kill(pid, 9)
                    os.waitpid(pid, 0)
                    self.fail("fork child cleanup timed out")
