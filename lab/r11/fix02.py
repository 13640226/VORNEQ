"""LAB-only FIX02 checks; never imported by the application candidate."""
import base64
import collections
import hashlib
import importlib
import importlib.metadata
import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import sys
import time
import unittest

CANDIDATE = "404bdeec2f2a0c5d65a06d1cf8d2e9ac7a1666ec"
TREE = "125a5c3e78facafceded150226ca5f8cce6ddafe"
EXPECTED = Path(__file__).with_name("expected-tests.txt")
LABELS = [
    "qualification.music_seek_r3_r11.browser_lab",
    "apps.music_studio.tests.test_seek_fix05_http_lifecycle",
    "apps.music_studio.tests.test_seek_range_retry_r12_fix02",
    "apps.music_studio.tests.test_seek_host_authority_r3_r7",
    "apps.music_studio.tests.test_seek_host_slots_r3_r5",
    "apps.music_studio.tests.test_seek_integrated_host_r3_r8",
]

def expected_ids():
    ids = EXPECTED.read_text().splitlines()
    assert len(ids) == len(set(ids)) == 38
    return set(ids)

def host_matches(text):
    out = []
    for line in text.splitlines():
        fields = line.split("#", 1)[0].split()
        if fields:
            out.extend(fields[0] for name in fields[1:] if name.lower().removesuffix(".") == "postgres")
    return out

def resolve():
    rows = socket.getaddrinfo("postgres", 5432, socket.AF_UNSPEC, socket.SOCK_STREAM, flags=0)
    return {(r[0], r[4][0]) for r in rows}

def validate_ids(rows):
    assert len(rows) == 38, len(rows)
    assert collections.Counter(r["id"] for r in rows) == collections.Counter(expected_ids())
    assert all(r["outcome"] == "passed" and r["duration_s"] >= 0 for r in rows)

def fast():
    assert host_matches("10.9.9.9 POSTGRES\n127.0.0.1 postgres") == ["10.9.9.9", "127.0.0.1"]
    assert host_matches("10.9.9.9 Postgres.\n127.0.0.1 x postgres#c") == ["10.9.9.9", "127.0.0.1"]
    assert host_matches("::1 postgres\n127.0.0.1 postgres") == ["::1", "127.0.0.1"]
    assert host_matches("127.0.0.1 postgres\n127.0.0.1 postgres") == ["127.0.0.1"] * 2
    assert host_matches("# 10.9.9.9 postgres\n127.0.0.1 postgres-db") == []
    assert host_matches(Path("/etc/hosts").read_text()) == ["127.0.0.1"]
    assert resolve() == {(socket.AF_INET, "127.0.0.1")}
    assert sorted(os.listdir("/sys/class/net")) == ["lo"]
    assert Path("/usr/sbin/chroot").is_file()
    old = subprocess.run(["getent","ahostsv4","postgres"], capture_output=True, timeout=5)
    print("R11F2_FAST_LEGACY_RC",old.returncode,repr(old.stdout[:4096]))
    rows = [{"id":i,"outcome":"passed","duration_s":0.0} for i in sorted(expected_ids())]
    validate_ids(rows)
    for bad in (rows[:-1], rows[:-1]+[rows[0]], [{**rows[0],"outcome":"failed"}]+rows[1:]):
        try: validate_ids(bad)
        except AssertionError: pass
        else: raise AssertionError("negative evidence fixture accepted")
    print("R11_FIX02_FAST_PREFLIGHT_PASS")

def preflight():
    assert os.getuid() != 0
    assert sorted(os.listdir("/sys/class/net")) == ["lo"]
    assert host_matches(Path("/etc/hosts").read_text()) == ["127.0.0.1"]
    assert resolve() == {(socket.AF_INET, "127.0.0.1")}
    print("R11F2_PYTHON_RESOLVER_PASS",flush=True)
    assert sys.version_info[:2] == (3,12)
    root = Path("/opt/seek-venv").resolve()
    assert Path(sys.prefix).resolve() == root
    for name in ("django","psycopg2","playwright","greenlet","pyee","babel"):
        m = importlib.import_module(name)
        assert Path(m.__file__).resolve().is_relative_to(root), name
        print("R11F2_IMPORT",name,m.__file__,flush=True)
    import psycopg2
    print("R11F2_PYTHON",sys.version, "LIBPQ",psycopg2.__libpq_version__,flush=True)
    assert importlib.metadata.version("playwright") == "1.57.0"
    sid = os.environ["SEEK_LAB_PG_SYSTEM_ID"]
    for key, name in (("DATABASE_URL","seek_browser_lab"),("VORNEQ_AI_LEDGER_DATABASE_URL","seek_browser_lab_ai_ledger")):
        with psycopg2.connect(os.environ[key],connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT current_database(),current_user,current_setting('server_version_num'),current_setting('fsync'),current_setting('synchronous_commit'),current_setting('full_page_writes'),(SELECT system_identifier::text FROM pg_control_system()),inet_server_addr()::text,inet_server_port(),pg_postmaster_start_time(),current_setting('data_checksums')")
                row = cur.fetchone()
                assert row[:9] == (name,"seek_lab","180007","on","on","on",sid,"127.0.0.1/32",5432) or row[:9] == (name,"seek_lab","180007","on","on","on",sid,"127.0.0.1",5432), row
                assert row[10]=="on",row
                cur.execute("SELECT name,setting,source FROM pg_settings WHERE name IN ('fsync','synchronous_commit','full_page_writes') ORDER BY name")
                values=cur.fetchall()
                assert len(values)==3 and all(v[1]=="on" and v[2] not in ("session","user") for v in values),values
                print("R11F2_APP_PG_IDENTITY",json.dumps(row,default=str),values,flush=True)
    try:
        conn=psycopg2.connect(os.environ["DATABASE_URL"],password="synthetic-wrong-password",connect_timeout=5)
    except psycopg2.OperationalError as exc:
        assert "password authentication failed" in str(exc), str(exc)
    else:
        conn.close()
        raise AssertionError("wrong password accepted")
    print("R11F2_APP_PG_AND_NEGATIVE_AUTH_PASS",flush=True)
    sys.path.insert(0,os.getcwd())
    from qualification.music_seek_r3_r7.browser_preflight import run
    run()
    import django
    django.setup()
    from django.test.runner import DiscoverRunner
    def flatten(s):
        for item in s:
            if isinstance(item, unittest.TestSuite): yield from flatten(item)
            else: yield item.id()
    observed=list(flatten(DiscoverRunner(verbosity=0).build_suite(LABELS)))
    assert len(observed)==38 and set(observed)==expected_ids(), observed
    print("R11F2_DJANGO_LOADER_IDS_PASS",flush=True)

def smoke():
    import http.server, threading, io, wave
    from playwright.sync_api import sync_playwright
    buf=io.BytesIO()
    with wave.open(buf,"wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(bytes(96000))
    audio=buf.getvalue()
    ranges=[]
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_GET(self):
            if self.path=="/":
                body=b'<audio id="a" src="/audio.wav" controls preload="auto"></audio>'
                self.send_response(200); self.send_header("Content-Type","text/html")
            elif self.path=="/audio.wav":
                m=re.fullmatch(r"bytes=(\d+)-(\d*)",self.headers.get("Range",""))
                if m:
                    start=int(m[1]); end=min(int(m[2]) if m[2] else len(audio)-1,len(audio)-1)
                    if start>end:
                        self.send_error(416);return
                    body=audio[start:end+1]; ranges.append((start,end))
                    self.send_response(206);self.send_header("Content-Range",f"bytes {start}-{end}/{len(audio)}")
                else:
                    body=audio;self.send_response(200)
                self.send_header("Content-Type","audio/wav");self.send_header("Accept-Ranges","bytes")
            else:
                self.send_error(404);return
            self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    server=http.server.ThreadingHTTPServer(("127.0.0.1",0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ["SEEK_BROWSER_BINARY"],headless=True,chromium_sandbox=True)
            try:
                print("R11F2_SMOKE_BROWSER_VERSION",browser.version,flush=True)
                proof=browser.new_page();proof.goto("chrome://sandbox",timeout=15000)
                proof.get_by_text("You are adequately sandboxed.",exact=True).wait_for(timeout=10000)
                rows=proof.locator("tr").evaluate_all("(rs)=>rs.map(r=>Array.from(r.querySelectorAll('td'),c=>c.textContent.trim()))")
                pairs=[r for r in rows if len(r)==2];status=dict(pairs)
                assert len(status)==len(pairs)
                assert status.get("Layer 1 Sandbox")=="Namespace" or status.get("Namespace Sandbox")=="Yes"
                assert all(status.get(k)=="Yes" for k in ("PID namespaces","Network namespaces","Seccomp-BPF sandbox"))
                proof.close()
                page=browser.new_page();page.goto(f"http://127.0.0.1:{server.server_port}/",timeout=15000)
                page.wait_for_function("document.querySelector('#a').readyState >= 1",timeout=15000)
                assert abs(page.locator("#a").evaluate("(a)=>a.duration")-3)<0.1
                page.locator("#a").evaluate("a=>{a.muted=true}")
                page.locator("#a").click()
                page.locator("#a").evaluate("a=>a.play()")
                page.wait_for_function("document.querySelector('#a').currentTime > 0.05",timeout=15000)
                page.locator("#a").evaluate("a=>{a.currentTime=2}")
                page.wait_for_function("!document.querySelector('#a').seeking && document.querySelector('#a').currentTime >= 2",timeout=15000)
                assert ranges, "no actual HTTP range"
                print("R11_FIX02_BROWSER_SMOKE_PASS",flush=True)
            finally: browser.close()
    finally:
        server.shutdown();server.server_close();thread.join(timeout=5)

def suite():
    # Keep the original entrypoint and labels. Instrument the standard result
    # class to record exact identities and actual outcomes without filtering.
    sys.path.insert(0,os.getcwd())
    out=Path("/home/seekrunner/r11-test-results.json")
    rows=[]; starts={}; orig={}
    cls=unittest.TextTestResult
    original_start=cls.startTest
    def start(self,test):
        starts[test.id()]=time.monotonic()
        return original_start(self,test)
    cls.startTest=start
    def wrap(name,outcome):
        method=getattr(cls,name)
        def record(self,test,*args,**kwargs):
            rows.append({"id":test.id(),"outcome":outcome,"duration_s":max(0,time.monotonic()-starts.get(test.id(),time.monotonic())),"skip_reason":str(args[0]) if outcome=="skipped" and args else None})
            return method(self,test,*args,**kwargs)
        return record
    for method,outcome in (("addSuccess","passed"),("addFailure","failed"),("addError","error"),("addSkip","skipped"),("addExpectedFailure","expected_failure"),("addUnexpectedSuccess","unexpected_success")):
        setattr(cls,method,wrap(method,outcome))
    try:
        runpy.run_module("qualification.music_seek_r3_r11.run_browser",run_name="__main__")
    finally:
        out.write_text(json.dumps(rows,sort_keys=True))
    validate_ids(rows)
    print("R11F2_STRUCTURED_TEST_RESULTS_PASS",flush=True)

def verify(serial, nonce, mode):
    raw=Path(serial).read_text(errors="replace").splitlines()
    prefix=f"R11F2_EVIDENCE_{nonce}="
    lines=[x.strip()[len(prefix):] for x in raw if x.strip().startswith(prefix)]
    assert len(lines)==1, "missing or duplicate evidence"
    payload=base64.b64decode(lines[0],validate=True)
    assert len(payload)<262144
    data=json.loads(payload)
    assert data["candidate"]==CANDIDATE and data["tree"]==TREE and data["mode"]==mode
    assert data["cleanup_rc"]==0 and data["original_rc"]==0
    validate_ids(data["tests"])
    assert data["log_sha256"] and re.fullmatch("[0-9a-f]{64}",data["log_sha256"])
    print("R11F2_EVIDENCE_SHA256="+hashlib.sha256(payload).hexdigest())
    print("R11F2_EVIDENCE_JSON="+json.dumps(data,separators=(",",":"),sort_keys=True))
    print("R11F2_HOST_EVIDENCE_VALIDATION_PASS")

if __name__=="__main__":
    command=sys.argv[1]
    if command=="fast":fast()
    elif command=="preflight":preflight()
    elif command=="smoke":smoke()
    elif command=="suite":suite()
    elif command=="verify":verify(*sys.argv[2:])
    else: raise SystemExit("unknown mode")
