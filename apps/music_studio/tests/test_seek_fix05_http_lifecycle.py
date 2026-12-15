"""FIX05 synthetic HTTP wire and response-lifecycle qualification.

No network, provider calls, live identities, or product settings changes.
The Django response-close cases do not simulate a real TCP disconnect.
"""
import io
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TransactionTestCase, override_settings

from apps.music_studio import audio_library as lib, services as s, stream_budget as sb
from apps.music_studio.tests.test_audio_library_03b import FLAGS, wav
from apps.music_studio.wav_intake import READ_BLOCK


@override_settings(**FLAGS, ROOT_URLCONF="apps.music_studio.tests.test_audio_library_03b",
                   VORNEQ_ENV="development",
                   VORNEQ_MUSIC_AUDIO_LAB_HOST_AUTHORITY_ENABLED=False,
                   VORNEQ_MUSIC_AUDIO_LAB_RANGE_RETRY_ENABLED=False,
                   VORNEQ_MUSIC_AUDIO_PROCESS_MAX_SNAPSHOTS=4,
                   VORNEQ_MUSIC_AUDIO_PROCESS_MAX_SNAPSHOT_BYTES=16*READ_BLOCK)
class Fix05HttpLifecycleTests(TransactionTestCase):
    def setUp(self):
        owner = get_user_model().objects.create_user("fix05-synthetic-owner")
        project = s.create_project(owner, "FIX05 synthetic byte integrity")
        # Non-uniform PCM catches wrong offsets even when response length is correct.
        self.raw = wav(READ_BLOCK*2)[:44] + bytes(range(256)) * (READ_BLOCK*2//256)
        self.row = lib.import_wav(owner, project.pk, io.BytesIO(self.raw), len(self.raw))
        self.client.force_login(owner)
        self.url = f"/lab-audio/{self.row.pk}/play/"
        self.budget = sb.SnapshotBudget()
        p = patch.object(sb, "_budget", self.budget)
        p.start()
        self.addCleanup(p.stop)

    def request(self, header, **extra):
        response = self.client.get(self.url, secure=True, HTTP_RANGE=header, **extra)
        self.addCleanup(response.close)
        return response

    def assert_range(self, header, start, end):
        response = self.request(header)
        try:
            self.assertEqual(response.status_code, 206)
            self.assertEqual(response["Content-Range"], f"bytes {start}-{end}/{len(self.raw)}")
            self.assertEqual(response["Accept-Ranges"], "bytes")
            self.assertEqual(response["ETag"], '"' + self.row.sha256 + '"')
            body = b"".join(response.streaming_content)
            self.assertEqual(int(response["Content-Length"]), len(body))
            self.assertEqual(body, self.raw[start:end+1])
        finally:
            response.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_suffix_range_exact_bytes(self):
        self.assert_range("bytes=-500", len(self.raw)-500, len(self.raw)-1)

    def test_open_ended_range_exact_bytes(self):
        self.assert_range("bytes=500-", 500, len(self.raw)-1)

    def test_multi_range_current_single_range_policy(self):
        # Characterize the existing bounded single-range endpoint, not
        # blanket RFC conformance for all satisfiable multi-range requests.
        with patch.object(lib, "verified_audio", side_effect=AssertionError("unexpected rebuild")) as read:
            response = self.request("bytes=0-100,200-300")
            self.assertEqual(response.status_code, 416)
            self.assertEqual(response["Content-Range"], f"bytes */{len(self.raw)}")
            self.assertEqual(int(response["Content-Length"]), len(response.content))
            self.assertEqual(response.content, b"")
            read.assert_not_called()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_if_range_mismatch_full_representation(self):
        response = self.request("bytes=1-7", HTTP_IF_RANGE='"wrong"')
        try:
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("Content-Range", response)
            body = b"".join(response.streaming_content)
            self.assertEqual(body, self.raw)
            self.assertEqual(int(response["Content-Length"]), len(body))
        finally:
            response.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_range_at_last_byte(self):
        last = len(self.raw)-1
        self.assert_range(f"bytes={last}-{last}", last, last)

    def test_range_past_eof_416_without_reconstruction(self):
        with patch.object(lib, "verified_audio", side_effect=AssertionError("unexpected rebuild")) as read:
            response = self.request(f"bytes={len(self.raw)}-")
            self.assertEqual(response.status_code, 416)
            self.assertEqual(response["Content-Range"], f"bytes */{len(self.raw)}")
            self.assertEqual(response.content, b"")
            self.assertEqual(response["Content-Length"], "0")
            read.assert_not_called()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_single_byte_range_zero_to_zero(self):
        self.assert_range("bytes=0-0", 0, 0)

    def test_snapshot_released_after_complete_206(self):
        response = self.request("bytes=44-65580")
        self.assertEqual(response.status_code, 206)
        self.assertEqual(self.budget.usage(), (1, len(self.raw)))
        iterator = iter(response.streaming_content)
        body = bytearray()
        while len(body) < 65581 - 44:
            body.extend(next(iterator))
        # Check before asking the iterator for StopIteration: last block
        # already detached, so the verified temporary file must be closed.
        self.assertEqual(bytes(body), self.raw[44:65581])
        self.assertEqual(self.budget.usage(), (0, 0))
        with self.assertRaises(StopIteration):
            next(iterator)
        response.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_snapshot_released_after_partial_response_close(self):
        response = self.request("bytes=44-")
        self.assertEqual(response.status_code, 206)
        iterator = iter(response.streaming_content)
        self.assertEqual(next(iterator), self.raw[44:44+READ_BLOCK])
        self.assertEqual(self.budget.usage(), (1, len(self.raw)))
        response.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_snapshot_released_after_unconsumed_response_close(self):
        response = self.request("bytes=0-3")
        self.assertEqual(response.status_code, 206)
        self.assertEqual(self.budget.usage(), (1, len(self.raw)))
        response.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_four_held_responses_fifth_denied_then_readmitted(self):
        held = []
        try:
            for _ in range(4):
                response = self.request("bytes=0-3")
                held.append(response)
                self.assertEqual(response.status_code, 206)
            self.assertEqual(self.budget.usage(), (4, 4*len(self.raw)))
            with patch.object(lib, "verified_audio", side_effect=AssertionError("unexpected rebuild")) as read:
                blocked = self.request("bytes=0-3")
                self.assertEqual(blocked.status_code, 429)
                self.assertEqual(blocked.content, b"")
                read.assert_not_called()
            held.pop().close()
            self.assertEqual(self.budget.usage(), (3, 3*len(self.raw)))
            again = self.request("bytes=0-3")
            held.append(again)
            self.assertEqual(again.status_code, 206)
            self.assertEqual(b"".join(again.streaming_content), self.raw[:4])
        finally:
            for response in held:
                response.close()
        self.assertEqual(self.budget.usage(), (0, 0))

    def test_snapshot_read_timeout_releases_charge(self):
        class TimedOut(io.BytesIO):
            def read(self, *args, **kwargs):
                raise TimeoutError("synthetic read timeout")
        stream = TimedOut(self.raw)
        with patch.object(lib, "verified_audio", return_value=(self.row, stream)):
            response = self.request("bytes=0-3")
            self.assertEqual(response.status_code, 206)
            with self.assertRaises(TimeoutError):
                next(iter(response.streaming_content))
            self.assertTrue(stream.closed)
            self.assertEqual(self.budget.usage(), (0, 0))
        response.close()
