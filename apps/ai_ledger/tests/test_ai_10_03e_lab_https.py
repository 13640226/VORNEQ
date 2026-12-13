"""Real loopback HTTPS tests; ephemeral keys, no external traffic."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import os
from pathlib import Path
import ssl
import tempfile
import threading
import time
import uuid
from unittest import skipUnless
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from django.conf import settings
from django.db import connections
from django.test import TransactionTestCase, override_settings

from apps.ai_core.providers import claude_offline as codec, claude_streaming as stream
from apps.ai_core.providers.exceptions import ProviderInvalidResponse, ProviderTimeout, ProviderUnavailable
from apps.ai_core.tests.test_ai_10_03d_claude_streaming import wire
from apps.ai_ledger import bound_ledger as ledger
from apps.ai_ledger import lab_https_authorization as auth, lab_https_transport as transport
from apps.ai_ledger.models import ProviderBudgetAccount, ProviderBoundReservation, ProviderTariff
from apps.ai_ledger.service import LEDGER_ALIAS

IS_PG = settings.DATABASES[LEDGER_ALIAS]["ENGINE"].endswith("postgresql")


def make_cert(directory, name, ip="127.0.0.1"):
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "VORNEQ fixture")])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-timedelta(minutes=2)).not_valid_after(now+timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False,
                                        key_encipherment=False, data_encipherment=False,
                                        key_agreement=False, key_cert_sign=True, crl_sign=True,
                                        encipher_only=False, decipher_only=False), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]),
                           critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False)
            .sign(key, hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM)
    certpath, keypath = directory/(name+".pem"), directory/(name+".key")
    certpath.write_bytes(pem)
    keypath.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                         serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    return pem, certpath, keypath


class LocalServer:
    def __init__(self, certpath, keypath, mode="normal"):
        self.mode = mode
        self.requests = []
        self.arrived = threading.Event()
        self.release = threading.Event()
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def do_POST(self):
                try:
                    body = self.rfile.read(int(self.headers["Content-Length"]))
                    fixture.requests.append((self.path, body, self.headers.get("Authorization"),
                                             self.headers.get("x-api-key")))
                    fixture.arrived.set()
                    mode = fixture.mode
                    if mode == "slow_headers":
                        fixture.release.wait(3)
                    data = wire()
                    self.send_response(302 if mode == "redirect" else 200)
                    self.send_header("Content-Type", "application/json" if mode == "wrong_type"
                                     else "text/event-stream")
                    self.send_header("Connection", "close")
                    if mode == "redirect":
                        self.send_header("Location", "https://127.0.0.1:1/forbidden")
                    if mode == "chunked":
                        self.send_header("Transfer-Encoding", "chunked")
                    else:
                        self.send_header("Content-Length", str(len(data)+(20 if mode=="truncated" else 0)))
                        if mode == "duplicate_length":
                            self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    if mode == "chunked":
                        for i in range(0, len(data), 31):
                            part = data[i:i+31]
                            self.wfile.write(f"{len(part):x}\r\n".encode()+part+b"\r\n")
                        self.wfile.write(b"0\r\n\r\n")
                    elif mode == "trickle":
                        for i in range(0, len(data), 10):
                            self.wfile.write(data[i:i+10])
                            self.wfile.flush()
                            if fixture.release.wait(.03):
                                break
                    else:
                        self.wfile.write(data)
                    self.wfile.flush()
                except (OSError, ssl.SSLError):
                    pass
                finally:
                    self.close_connection = True

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(certpath, keypath)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=.02),
                                       daemon=True)
        self.thread.start()

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)


@skipUnless(IS_PG, "disposable PostgreSQL required")
@override_settings(VORNEQ_ENV="development", VORNEQ_AI_LEDGER_ENABLED=False,
                   VORNEQ_AI_EMERGENCY_STOP=False)
class LabHttpsTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        env = patch.dict(os.environ, {"VORNEQ_QUARANTINE_CI_DB_TEST_MODE":
                                       "DISPOSABLE_DJANGO_TEST_ONLY"})
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.pem, self.cert, self.key = make_cert(self.dir, "server")
        self.authority = ed25519.Ed25519PrivateKey.generate()
        self.public = self.authority.public_key().public_bytes_raw()
        self.plan = stream.prepare(model_id=codec.MODEL_ID, question="سلام", language="fa")
        tariff = ProviderTariff.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID,
            version="v1", input_price_micro_per_mtok=1_000_000,
            output_price_micro_per_mtok=4_000_000, max_input_tokens=codec.MAX_USAGE_INPUT,
            max_output_tokens=codec.OUTPUT_TOKENS, evidence_ref="fixture:synthetic")
        self.amount = ledger._ceil_cost(codec.MAX_USAGE_INPUT, self.plan.max_output_tokens,
                                       1_000_000, 4_000_000)
        self.account = ProviderBudgetAccount.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID,
            active_tariff=tariff, total_allowance_micro=self.amount*10, emergency_stop=False)
        self.kw = dict(account_id=self.account.id, request_id=uuid.uuid4(), actor_id=7)
        self.receipt = ledger.reserve(self.plan, **self.kw)

    def server(self, mode="normal", cert=None, key=None):
        srv = LocalServer(cert or self.cert, key or self.key, mode)
        self.addCleanup(srv.close)
        return srv

    def grant(self, srv, **kw):
        g = auth.LabGrant(**self.kw, provider_id=self.plan.provider_id, model_id=self.plan.model_id,
                          body_sha256=hashlib.sha256(self.plan.body).hexdigest(),
                          binding_sha256=self.receipt.binding_sha256, tariff_version="v1",
                          input_price=1_000_000, output_price=4_000_000,
                          max_reserved_micro=self.amount, expires_at=int(time.time())+60,
                          port=srv.port, cert_sha256=auth.certificate_digest(self.pem))
        return replace(g, **kw)

    def send(self, srv, grant=None, **kw):
        grant = self.grant(srv) if grant is None else grant
        args = dict(grant=grant, signature=self.authority.sign(auth.payload(grant)),
                    authority_key=self.public, certificate=self.pem, cancel=threading.Event(),
                    idle_ms=1000, total_ms=3000)
        args.update(kw)
        return transport.dispatch_lab(self.plan, **args)

    def state(self, expected, finalized=0, uncertain=0):
        row = ProviderBoundReservation.objects.using(LEDGER_ALIAS).get(pk=self.kw["request_id"])
        self.assertEqual(row.state, expected)
        self.account.refresh_from_db(using=LEDGER_ALIAS)
        self.assertEqual(self.account.finalized_micro, finalized)
        self.assertEqual(self.account.uncertain_micro, uncertain)
        self.assertEqual(self.account.reserved_micro,
                         self.amount if expected in ("reserved","dispatched") else 0)

    def test_tls_exact_request_and_one_time_receipt(self):
        srv = self.server()
        self.assertEqual(self.send(srv).usage, (15,4))
        self.assertEqual(srv.requests, [("/v1/messages", self.plan.body, None, None)])
        self.state("finalized", finalized=31)
        with self.assertRaises(ledger.BindingRefused):
            self.send(srv)
        self.assertEqual(len(srv.requests),1)

    def test_chunked_sse(self):
        srv = self.server("chunked")
        self.assertEqual(self.send(srv).text, "سلام دنیا")
        self.state("finalized", finalized=31)

    def test_bad_signature_expiry_binding_tariff_and_cap(self):
        srv = self.server()
        bad = [
            (self.grant(srv), {"signature": b"0"*64}),
            (self.grant(srv, expires_at=int(time.time())-1), {}),
            (self.grant(srv, expires_at=int(time.time())+500), {}),
            (self.grant(srv, body_sha256="0"*64), {}),
            (self.grant(srv, binding_sha256="0"*64), {}),
            (self.grant(srv, actor_id=8), {}),
            (self.grant(srv, tariff_version="other"), {}),
            (self.grant(srv, input_price=2_000_000), {}),
            (self.grant(srv, max_reserved_micro=self.amount-1), {}),
            (self.grant(srv, cert_sha256="0"*64), {}),
        ]
        for grant, kw in bad:
            with self.subTest(grant=grant), self.assertRaises(ledger.BindingRefused):
                self.send(srv, grant, **kw)
        self.assertEqual(srv.requests, [])
        self.state("reserved")

    def test_hosted_and_stop_before_socket(self):
        srv = self.server()
        for setting in ({"VORNEQ_ENV":"production"}, {"VORNEQ_AI_EMERGENCY_STOP":True}):
            with override_settings(**setting), patch("apps.ai_ledger.lab_https_transport.socket.socket") as sock:
                with self.assertRaises(ledger.BindingRefused):
                    self.send(srv)
                sock.assert_not_called()
        self.state("reserved")

    def test_wrong_trust_no_http(self):
        _, cert, key = make_cert(self.dir, "other")
        srv = self.server(cert=cert,key=key)
        with self.assertRaises(ProviderUnavailable):
            self.send(srv)
        self.assertEqual(srv.requests, [])
        self.state("uncertain", uncertain=self.amount)

    def test_wrong_san_no_http(self):
        pem, cert, key = make_cert(self.dir, "wrong", "127.0.0.2")
        srv = self.server(cert=cert,key=key)
        with self.assertRaises(ProviderUnavailable):
            self.send(srv,self.grant(srv,cert_sha256=auth.certificate_digest(pem)),certificate=pem)
        self.assertEqual(srv.requests, [])
        self.state("uncertain", uncertain=self.amount)

    def test_redirect_no_follow(self):
        srv = self.server("redirect")
        with self.assertRaises(ProviderUnavailable):
            self.send(srv)
        self.assertEqual(len(srv.requests),1)
        self.state("uncertain", uncertain=self.amount)

    def test_duplicate_framing(self):
        srv = self.server("duplicate_length")
        with self.assertRaises(ProviderInvalidResponse):
            self.send(srv)
        self.state("uncertain", uncertain=self.amount)

    def test_wrong_content_type(self):
        srv = self.server("wrong_type")
        with self.assertRaises(ProviderInvalidResponse):
            self.send(srv)
        self.state("uncertain", uncertain=self.amount)

    def test_truncated_body(self):
        srv = self.server("truncated")
        with self.assertRaises(ProviderUnavailable):
            self.send(srv)
        self.state("uncertain", uncertain=self.amount)

    def test_actual_idle_timeout(self):
        srv = self.server("slow_headers")
        with self.assertRaises(ProviderTimeout):
            self.send(srv,idle_ms=200,total_ms=2000)
        self.assertTrue(srv.arrived.is_set())
        self.state("uncertain", uncertain=self.amount)

    def test_actual_total_deadline(self):
        srv = self.server("trickle")
        start = time.monotonic()
        with self.assertRaises(ProviderTimeout):
            self.send(srv,idle_ms=500,total_ms=650)
        self.assertLess(time.monotonic()-start,2.5)
        self.assertTrue(srv.arrived.is_set())
        self.state("uncertain", uncertain=self.amount)

    def test_actual_cancellation_during_headers(self):
        srv = self.server("slow_headers")
        cancel = threading.Event()
        def trigger():
            if srv.arrived.wait(3):
                cancel.set()
        t = threading.Thread(target=trigger,daemon=True)
        t.start()
        try:
            with self.assertRaises(stream.StreamCancelled):
                self.send(srv,cancel=cancel,idle_ms=1500,total_ms=3000)
        finally:
            t.join(timeout=3)
        self.assertTrue(srv.arrived.is_set())
        self.state("uncertain", uncertain=self.amount)

    def test_concurrent_replay(self):
        srv = self.server()
        grant = self.grant(srv)
        barrier = threading.Barrier(2)
        def run(_):
            connections.close_all()
            try:
                barrier.wait(timeout=10)
                try:
                    self.send(srv,grant)
                    return "ok"
                except ledger.BindingRefused:
                    return "refused"
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(run,range(2)))
        self.assertCountEqual(outcomes,["ok","refused"])
        self.assertEqual(len(srv.requests),1)
        self.state("finalized", finalized=31)

    def test_cancel_before_consume(self):
        srv = self.server()
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(stream.StreamCancelled):
            self.send(srv,cancel=cancel)
        self.assertEqual(srv.requests,[])
        self.state("reserved")
