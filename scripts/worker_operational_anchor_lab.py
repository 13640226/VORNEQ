"""Local Git receive-side rehearsal, never a GitHub/Render release adapter.

A separate simulated signer journal commits first. Git receives one signed
checkpoint at a time; ordinary ref locking supplies compare-and-swap.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
from uuid import uuid4

from scripts import worker_external_anchor_lab as cp
from scripts.worker_hosted_policy import validate_witness_binding
from scripts.worker_release_governance import Hold

MODE = "C3_OPERATIONAL_ANCHOR_DISPOSABLE_ONLY"
REF = "refs/heads/anchor"
NULL = "0" * 40


def guard():
    cp.guard()
    if os.getenv("VORNEQ_C3_OPERATIONAL_ANCHOR_LAB") != MODE:
        raise Hold("OPERATIONAL_ANCHOR_LAB_ONLY")


def git(repo, *args, data=None, quarantine=False):
    guard()
    allowed = {"GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
               "GIT_QUARANTINE_PATH"} if quarantine else set()
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("GIT_") or k in allowed}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null",
               GIT_ALLOW_PROTOCOL="file", GIT_AUTHOR_NAME="Disposable anchor lab",
               GIT_AUTHOR_EMAIL="lab@example.invalid",
               GIT_COMMITTER_NAME="Disposable anchor lab",
               GIT_COMMITTER_EMAIL="lab@example.invalid",
               GIT_TERMINAL_PROMPT="0", GIT_NO_REPLACE_OBJECTS="1")
    try:
        p = subprocess.run(["git", "-C", str(repo), *map(str, args)],
                           input=data, capture_output=True, timeout=15, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        raise Hold("LAB_GIT_UNAVAILABLE") from exc
    if p.returncode:
        raise Hold("LAB_GIT_REFUSED: " + p.stderr.decode(errors="replace")[-1200:])
    return p.stdout


def pin(pub):
    return hashlib.sha256(Path(pub).read_bytes()).hexdigest()


def check_pin(pub, expected):
    try:
        if pin(pub) != expected:
            raise Hold("SIGNER_PUBLIC_KEY_PIN_MISMATCH")
    except OSError as exc:
        raise Hold("SIGNER_PUBLIC_KEY_UNAVAILABLE") from exc


def oid(value):
    if (type(value) is not str or len(value) != 40
            or any(c not in "0123456789abcdef" for c in value)):
        raise Hold("GIT_OID_INVALID")
    return value


def head(repo):
    return oid(git(repo, "rev-parse", "--verify", REF).decode().strip())


def history(repo, tip, pub, expected_pin, quarantine=False):
    guard()
    check_pin(pub, expected_pin)
    def g(*args):
        return git(repo, *args, quarantine=quarantine)
    commits = g("rev-list", "--max-count=4", "--reverse", oid(tip)).decode().splitlines()
    if not 1 <= len(commits) <= 3:
        raise Hold("GIT_HISTORY_LENGTH_INVALID")
    rows = []
    previous = None
    for i, commit in enumerate(commits):
        parents = g("rev-list", "--parents", "-n", "1", commit).decode().split()
        if parents != ([commit] if previous is None else [commit, previous]):
            raise Hold("GIT_NONLINEAR_HISTORY")
        entries = g("ls-tree", commit).decode().splitlines()
        names = [entry.split("\t", 1)[-1] for entry in entries]
        if names != ["checkpoint.json", "checkpoint.sig"] or any(
            not e.startswith("100644 blob ") for e in entries
        ):
            raise Hold("GIT_CHECKPOINT_TREE_INVALID")
        values = []
        for name, limit in (("checkpoint.json", cp.MAX_RECORD), ("checkpoint.sig", 64)):
            spec = commit + ":" + name
            if not 1 <= int(g("cat-file", "-s", spec)) <= limit:
                raise Hold("GIT_CHECKPOINT_SIZE_INVALID")
            values.append(g("cat-file", "blob", spec))
        rows.append((i, *values))
        previous = commit
    cp.validate(rows, pub)
    return rows, commits


def receive(repo, pub, expected_pin):
    """Server hook validates exactly one linear signed append; Git locks ref."""
    guard()
    updates = sys.stdin.read(512).splitlines()
    if len(updates) != 1:
        raise Hold("GIT_MULTIPLE_UPDATES_REFUSED")
    old, new, ref = updates[0].split()
    if ref != REF or oid(new) == NULL:
        raise Hold("GIT_REF_OR_DELETE_REFUSED")
    oid(old)
    rows, commits = history(repo, new, pub, expected_pin, quarantine=True)
    if old == NULL:
        if len(commits) != 1:
            raise Hold("GIT_GENESIS_ONLY")
    elif len(commits) < 2 or commits[-2] != old:
        raise Hold("GIT_APPEND_ONLY")
    print("SIGNED_APPEND_ONLY_PASS", file=sys.stderr)


def init_server(server, pub, expected_pin):
    guard()
    server = Path(server)
    server.mkdir()
    git(server, "init", "--bare", "--object-format=sha1")
    for name in ("receive.denyDeletes", "receive.denyNonFastForwards", "receive.fsckObjects"):
        git(server, "config", name, "true")
    cmd = " ".join(shlex.quote(str(x)) for x in (
        sys.executable, "-m", "scripts.worker_operational_anchor_lab", "receive",
        server.resolve(), Path(pub).resolve(), expected_pin))
    hook = server / "hooks/pre-receive"
    source = Path(__file__).resolve().parents[1]
    hook.write_text("#!/bin/sh\ncd " + shlex.quote(str(source)) + "\nexec " + cmd + "\n",
                    encoding="utf-8")
    hook.chmod(0o755)


def prepare(client, server, expected, signed):
    """A fresh local client constructs exactly one commit on an expected ref."""
    client = Path(client)
    client.mkdir()
    git(client, "init", "--object-format=sha1")
    if expected != NULL:
        git(client, "fetch", "--no-tags", str(Path(server).resolve()), REF)
        if git(client, "rev-parse", "FETCH_HEAD").decode().strip() != oid(expected):
            raise Hold("GIT_FETCH_CAS_REFUSED")
    tree_lines = []
    for name, data in zip(("checkpoint.json", "checkpoint.sig"), signed, strict=True):
        obj = oid(git(client, "hash-object", "-w", "--stdin", data=data).decode().strip())
        tree_lines.append(f"100644 blob {obj}\t{name}\n")
    tree = oid(git(client, "mktree", data="".join(tree_lines).encode()).decode().strip())
    parents = [] if expected == NULL else ["-p", expected]
    return oid(git(client, "commit-tree", tree, *parents,
                   "-m", "Lab checkpoint " + uuid4().hex).decode().strip())


def push(client, server, new):
    # No force or bypass. Receive-pack checks the advertised old ref under lock.
    out = git(client, "push", "--porcelain", str(Path(server).resolve()), oid(new) + ":" + REF)
    if not any(line.startswith((b" \t", b"*\t")) for line in out.splitlines()):
        raise Hold("GIT_CAS_NO_NEW_UPDATE")
    if head(server) != new:
        raise Hold("GIT_READBACK_MISMATCH")


def init_offline(folder):
    """Fixture bootstrap; private key and signer journal never enter Git."""
    guard()
    folder = Path(folder)
    folder.mkdir(mode=0o700)
    key, pub = folder / "signer.pem", folder / "trusted.pem"
    cp.openssl("genpkey", "-algorithm", "ED25519", "-out", key)
    key.chmod(0o600)
    cp.openssl("pkey", "-in", key, "-pubout", "-out", pub)
    genesis = cp.make(key, 0, cp.ZERO, None)
    cp.create_store(folder / "witness.db", genesis)
    return genesis, pin(pub)


def offline_advance(folder, expected_pin, public_rows, seq, binding):
    """Simulated offline signing ceremony; no Git credentials or network."""
    guard()
    folder = Path(folder)
    pub, key = folder / "trusted.pem", folder / "signer.pem"
    check_pin(pub, expected_pin)
    try:
        info, directory = key.lstat(), folder.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                or info.st_nlink != 1 or info.st_uid != os.getuid()
                or not stat.S_ISDIR(directory.st_mode) or directory.st_mode & 0o077
                or directory.st_uid != os.getuid()):
            raise Hold("SIGNING_KEY_PERMISSIONS_INVALID")
    except OSError as exc:
        raise Hold("SIGNING_KEY_UNAVAILABLE") from exc
    binding = validate_witness_binding(*binding)
    if type(seq) is not int or seq not in (1, 2):
        raise Hold("SIGNING_SEQUENCE_INVALID")
    with cp.tx(folder / "witness.db", True) as db:
        old = cp.rows(db)
        h = cp.validate(old, pub)
        if old != public_rows:
            raise Hold("OFFLINE_GIT_DIVERGENCE")
        if h[0] != seq - 1 or (seq == 2 and h[2] != binding):
            raise Hold("AUTHORIZATION_ALREADY_BURNED_OR_INVALID")
        signed = cp.make(key, seq, h[1], binding)
        cp.validate(old + [(seq, *signed)], pub)
        db.execute("INSERT INTO checkpoint VALUES(?,?,?)", (seq, *signed))
    return signed


def compare_offline(folder, public_rows, expected_pin):
    guard()
    pub = Path(folder) / "trusted.pem"
    check_pin(pub, expected_pin)
    rows, state = cp.read(Path(folder) / "witness.db", pub)
    if rows != public_rows:
        raise Hold("OFFLINE_GIT_DIVERGENCE")
    return state


if __name__ == "__main__":
    try:
        if len(sys.argv) != 5 or sys.argv[1] != "receive":
            raise Hold("LAB_COMMAND_REFUSED")
        receive(*sys.argv[2:])
    except Exception as exc:
        print("ANCHOR_RECEIVE_HOLD: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
