"""LAB: exercise actual kernel locks across independent Linux processes."""
import os
import select
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import skipUnless

from django.test import SimpleTestCase

from qualification.music_seek_r3_r5.host_slots import acquire, HostBusy


@skipUnless(sys.platform == "linux", "Linux host admission prototype")
class HostSlotProcessTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        os.chmod(self.root, 0o700)
        for i in range(2):
            fd = os.open(self.root / f"slot-{i}", os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
            os.close(fd)

    def start_worker(self):
        code = ("import sys; from qualification.music_seek_r3_r5.host_slots import acquire; "
                "lease=acquire(sys.argv[1],2,64,52); "
                "print('ADMITTED',flush=True); sys.stdin.read(1); lease.close()")
        proc = subprocess.Popen([sys.executable, "-c", code, str(self.root)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop_worker, proc)
        ready, _, _ = select.select([proc.stdout], [], [], 15)
        self.assertTrue(ready, "worker admission deadline exceeded")
        self.assertEqual(proc.stdout.readline().strip(), "ADMITTED")
        return proc

    @staticmethod
    def stop_worker(proc):
        if proc.poll() is None:
            proc.kill()
        proc.communicate(timeout=10)

    def test_two_processes_exhaust_shared_host_and_crash_releases(self):
        a, b = self.start_worker(), self.start_worker()
        self.assertNotEqual(a.pid, b.pid)
        with self.assertRaises(HostBusy):
            acquire(str(self.root), 2, 64, 52)
        a.kill()
        a.wait(timeout=10)
        with acquire(str(self.root), 2, 64, 52):
            with self.assertRaises(HostBusy):
                acquire(str(self.root), 2, 64, 52)
        b.stdin.write("x")
        b.stdin.flush()
        self.assertEqual(b.wait(timeout=10), 0)
        with acquire(str(self.root), 2, 64, 52), acquire(str(self.root), 2, 64, 52):
            with self.assertRaises(HostBusy):
                acquire(str(self.root), 2, 64, 52)

    def test_fixed_slot_size_and_private_file_gate(self):
        with self.assertRaises(ValueError):
            acquire(str(self.root), 2, 64, 65)
        os.chmod(self.root / "slot-0", 0o644)
        with self.assertRaises(PermissionError):
            acquire(str(self.root), 2, 64, 52)
