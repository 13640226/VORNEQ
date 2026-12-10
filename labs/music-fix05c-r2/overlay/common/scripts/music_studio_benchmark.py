"""MUSIC-STUDIO-02A FIX-05E: synthetic resource benchmark for the music studio service paths.

Development tool only (synthetic data, local disposable database, no network). Usage:

    python scripts/music_studio_benchmark.py --mode warm --runs 60 --out warm.json
    python scripts/music_studio_benchmark.py --mode cold-one --out run.json   # one fresh process

Measures wall/CPU time per operation for the historical 100k-note fixture
(16 tracks x 6250 notes, canonical digest 4f70a827...). These are persistence /
verification / export paths - NOT semantic music analysis (no such path exists yet).
"""
import argparse
import json
import os
import resource
import statistics
import sys
import time
import tracemalloc
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402
from django.db import connection  # noqa: E402
from django.test.utils import CaptureQueriesContext  # noqa: E402

from apps.ai_core.music_core import (ZERO, InstrumentAssignment, KeyMap, KeyPoint, MeterMap,  # noqa: E402
                                     MeterPoint, MusicEvent, MusicTime, NoteEvent, Score,
                                     SoundingPitch, TempoMap, TempoPoint, Track, serialize)
from apps.ai_core.music_core import SYNTHETIC_OWNER  # noqa: E402
from apps.ai_core.music_core.ownership import OwnerRef, Provenance  # noqa: E402
from apps.music_studio import services as s  # noqa: E402

HISTORICAL = "4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d"


def fixture():
    tracks = tuple(
        Track("t%02d" % k, "Track %d" % k, "vorneq:role:generic", "AUTHORED", InstrumentAssignment(k % 16, k),
              tuple(MusicEvent(MusicTime.of(i, 4), NoteEvent(SoundingPitch.from_midi(24 + k * 5, (i % 7) - 3),
                                                            MusicTime.of(1, 8), 1 + (i % 127)))
                    for i in range(6250)))
        for k in range(16))
    return Score("Benchmark 100k", Provenance("SYNTHETIC_TEST", SYNTHETIC_OWNER, "core-v2-benchmark"),
                 MusicTime.of(6250 // 4 + 4), TempoMap((TempoPoint(ZERO, 140000),)),
                 MeterMap((MeterPoint(ZERO, 4, 4),)), KeyMap((KeyPoint(ZERO, "C major"),)), tracks)


def timed(fn):
    t0, c0 = time.perf_counter(), time.process_time()
    with CaptureQueriesContext(connection) as q:
        out = fn()
    wall, cpu, n = time.perf_counter() - t0, time.process_time() - c0, len(q)
    # The query log keeps the SQL text incl. multi-MB parameters: drop it, or it is
    # counted as (fake) resident memory of the studio code.
    connection.queries_log.clear()
    del q
    return out, {"wall_s": wall, "cpu_s": cpu, "queries": n}


def one_chain(user, n, trace=False):
    res = {"rss_baseline_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}

    def step(name, fn):
        if trace:
            tracemalloc.start()
        out, m = timed(fn)
        if trace:
            m["py_alloc_peak_bytes"] = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        m["rss_highwater_bytes"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        res[name] = m
        return out

    base = step("build_validate", fixture)
    assert step("canonical_digest", lambda: serialize.digest(base)) == HISTORICAL, "historical fixture digest mismatch"
    score = replace(base, title=f"Benchmark 100k #{n}",
                    provenance=Provenance("USER_AUTHORED", OwnerRef("user", f"user-{user.pk}")))
    text = step("serialize", lambda: s.score_to_json(score))
    res["payload_bytes"] = len(text.encode("utf-8"))
    # Paired measurements, never a sum of independent percentile estimates.
    for name, second in (("build_plus_serialize", "serialize"), ("build_plus_digest", "canonical_digest")):
        first = res["build_validate"]
        other = res[second]
        res[name] = {"wall_s": first["wall_s"] + other["wall_s"],
                     "cpu_s": first["cpu_s"] + other["cpu_s"],
                     "queries": first["queries"] + other["queries"],
                     "rss_highwater_bytes": max(first["rss_highwater_bytes"], other["rss_highwater_bytes"])}
    project = s.create_project(user, f"bench-{n}")
    row = step("save_version_db_write", lambda: s.save_score_version(user, project.pk, score))
    core = step("read_version_db_read_verify", lambda: s.read_score_version(user, row.pk))
    step("summary", lambda: s.score_summary(core))
    for kind in ("v2json", "midi", "musicxml"):
        try:
            out = step(f"export_{kind}", lambda: s.export_version(user, row.pk, kind))
            res[f"export_{kind}"]["artifact_bytes"] = out.size
            step(f"download_{kind}", lambda: s.stored_export(user, row.pk, kind))
        except s.ExportUnrepresentable:
            res[f"export_{kind}"] = {"result": "EXPORT_UNREPRESENTABLE_V2"}
    s.delete_project(user, project.pk)
    return res


def stats(values):
    v = sorted(values)
    pct = lambda p: v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))]  # noqa: E731
    return {"n": len(v), "median": statistics.median(v), "mean": statistics.fmean(v), "p95": pct(95),
            "p99": pct(99), "max": v[-1], "min": v[0]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("warm", "cold-one", "trace", "setup", "op"), required=True)
    ap.add_argument("--op", choices=("read_verify", "export_v2json", "download_v2json", "version_page"))
    ap.add_argument("--version")
    ap.add_argument("--runs", type=int, default=60)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    settings.VORNEQ_MUSIC_STUDIO_ENABLED = True
    settings.VORNEQ_MUSIC_STUDIO_MAX_USER_BYTES = 1 << 40
    settings.VORNEQ_MUSIC_STUDIO_MAX_PROJECT_BYTES = 1 << 40
    settings.VORNEQ_MUSIC_STUDIO_MAX_JOB_MEMORY_BYTES = 1 << 40     # measure, do not refuse
    user, _ = get_user_model().objects.get_or_create(username="music-benchmark")
    meta = {"python": sys.version.split()[0], "db": connection.vendor,
            "db_version": connection.cursor().connection.server_version if connection.vendor == "postgresql" else None,
            "mode": a.mode, "fixture": "16 tracks x 6250 notes = 100000", "fixture_digest": HISTORICAL}
    if a.mode == "setup":                                         # one persisted 100k version
        score = replace(fixture(), provenance=Provenance("USER_AUTHORED", OwnerRef("user", f"user-{user.pk}")))
        project = s.create_project(user, "bench-persisted")
        row = s.save_score_version(user, project.pk, score)
        out = {**meta, "version": str(row.pk)}
    elif a.mode == "op":                                          # one request-sized operation, fresh process
        from apps.music_studio.models import MusicArtifact
        if a.op == "export_v2json":
            MusicArtifact.objects.filter(version_id=a.version, kind="v2json").delete()
        elif a.op == "download_v2json" and not MusicArtifact.objects.filter(version_id=a.version, kind="v2json").exists():
            s.export_version(user, a.version, "v2json")
        connection.queries_log.clear()
        base = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        fn = {"read_verify": lambda: s.read_score_version(user, a.version),
              "export_v2json": lambda: s.export_version(user, a.version, "v2json"),
              "download_v2json": lambda: s.stored_export(user, a.version, "v2json"),
              "version_page": lambda: s.score_summary(s.read_score_version(user, a.version))}[a.op]
        _, m = timed(fn)
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
        out = {**meta, "op": a.op, **m, "rss_before_bytes": base, "rss_peak_bytes": peak,
               "rss_delta_bytes": peak - base}
    elif a.mode == "cold-one":
        chain = one_chain(user, os.getpid())
        out = {**meta, "chain": chain, "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024}
    elif a.mode == "trace":
        out = {**meta, "chain": one_chain(user, os.getpid(), trace=True)}
    else:
        one_chain(user, -1)                                       # warm-up, not counted
        runs = [one_chain(user, i) for i in range(a.runs)]
        ops = [k for k, v in runs[0].items() if isinstance(v, dict) and "wall_s" in v]
        out = {**meta, "runs": a.runs,
               "wall_s": {op: stats([r[op]["wall_s"] for r in runs]) for op in ops},
               "cpu_s": {op: stats([r[op]["cpu_s"] for r in runs]) for op in ops},
               "queries": {op: runs[0][op]["queries"] for op in ops},
               "payload_bytes": runs[0]["payload_bytes"],
               "artifact_bytes": {k: runs[0][k].get("artifact_bytes", runs[0][k].get("result"))
                                  for k in runs[0] if k.startswith("export_")},
               "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
               "raw_runs": runs}
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1, default=str)
    print(a.out)


if __name__ == "__main__":
    main()
