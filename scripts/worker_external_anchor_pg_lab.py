"""Run with the two existing disposable PG18 fixtures and a separate state mount."""
import sys
import shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from scripts import worker_hosted_receipt_lab as pg
from scripts import worker_external_anchor_lab as a
from scripts.worker_release_governance import Hold

ROOT = Path("/state")
B = (pg.AUTH, pg.SHA, 1, pg.DIGEST)
OTHER = ("C3-LAB-OTHER-001", pg.SHA, 1, pg.DIGEST)
NEW = ("C3-LAB-NEW-001", pg.SHA, 1, pg.DIGEST)


def main():
    a.guard()
    pg.guard()
    pg.cluster_ids()
    phase = sys.argv[1] if len(sys.argv) == 2 else ""
    if phase == "setup":
        for host in pg.HOSTS:
            pg.provision(host)
            pg.acl_tests(host)
        anchor = a.LabAnchor.bootstrap(ROOT)
        assert anchor.current()[0] == 0
        shutil.copyfile(anchor.anchor, ROOT / "preconsume-anchor.db")
        print("EXTERNAL_ANCHOR_GENESIS_PASS")
    elif phase == "consume":
        anchor = a.LabAnchor.open(ROOT)
        def attempt(binding):
            try:
                return a.candidate(anchor, binding, pg.consume, pg.snapshot)
            except Hold:
                return "HOLD"
        with ThreadPoolExecutor(max_workers=2) as pool:
            result = sorted(pool.map(attempt, (B, OTHER)))
        assert result == ["HOLD", "LAB_EXTERNAL_ANCHOR_COMPLETE_LIVE_HOLD"]
        seq, _, binding = anchor.current()
        assert seq == 2 and pg.snapshot("receipts") == pg.snapshot("witness") == ("consumed", *binding)
        print("SIGNED_CHECKPOINT_SEQUENCE_0_1_2_PASS ATOMIC_CONSUMPTION_PASS")
    elif phase == "restore-check":
        anchor = a.LabAnchor.open(ROOT)
        assert anchor.current()[0] == 2
        for host in pg.HOSTS:
            assert pg.snapshot(host) == ("frozen", None, None, None, None)
        for binding in (B, OTHER, NEW):
            try:
                a.candidate(anchor, binding, pg.consume, pg.snapshot)
            except Hold as exc:
                assert str(exc) == "AUTHORIZATION_ALREADY_BURNED_OR_INVALID"
            else:
                raise AssertionError("restored databases admitted replay")
        for host in pg.HOSTS:
            assert pg.snapshot(host) == ("frozen", None, None, None, None)
        print("DOUBLE_DATABASE_RESTORE_REPLAY_DENIED=3")
        # Restore the actual stale signed journal too; the independent lab
        # witness is not restored and must reject before any PG write.
        shutil.copyfile(ROOT / "preconsume-anchor.db", anchor.anchor)
        for binding in (B, OTHER, NEW):
            try:
                a.candidate(anchor, binding, pg.consume, pg.snapshot)
            except Hold as exc:
                assert str(exc) == "ANCHOR_OFFLINE_DIVERGENCE"
            else:
                raise AssertionError("restored anchor admitted replay")
        for host in pg.HOSTS:
            assert pg.snapshot(host) == ("frozen", None, None, None, None)
        print("STALE_ANCHOR_AND_DOUBLE_DATABASE_RESTORE_DENIED=3")
        print("EXTERNAL_ANCHOR_LAB_PASS LIVE_RELEASE_HOLD")
    else:
        raise Hold("EXTERNAL_ANCHOR_PHASE_REFUSED")


if __name__ == "__main__":
    main()
