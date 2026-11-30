from dataclasses import replace
import json
import unittest
import uuid

from apps.ai_core.providers import claude_offline as codec, claude_streaming as stream
from apps.ai_core.providers.exceptions import (
    ProviderInvalidResponse, ProviderOutputLimited, ProviderTimeout, ProviderUnavailable,
)
from apps.ai_ledger.offline_dispatch_contract import LabRefused, bind


def events():
    return [
        {"type": "message_start", "message": {
            "id": "msg_fixture", "type": "message", "role": "assistant", "model": codec.MODEL_ID,
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 15, "output_tokens": 1}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "ping"},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "سلام"}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": " "}},
        {"type": "content_block_stop", "index": 0},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "text_delta", "text": "دنیا"}},
        {"type": "content_block_stop", "index": 1},
        {"type": "message_delta", "delta": {"stop_reason": None, "stop_sequence": None},
         "usage": {"output_tokens": 2}},
        {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
         "usage": {"output_tokens": 4}},
        {"type": "message_stop"},
    ]


def wire(items=None, newline=b"\n"):
    items = events() if items is None else items
    return b"".join(b"event: " + e["type"].encode() + newline + b"data: " +
                    json.dumps(e, ensure_ascii=False).encode() + newline + newline for e in items)


def transcript(items=None, *, outcome="complete", step=47, newline=b"\n"):
    data = wire(items, newline)
    return stream.FixtureTranscript(tuple(stream.FixtureChunk(data[i:i+step])
                                         for i in range(0, len(data), step)), outcome)


class StreamingTests(unittest.TestCase):
    def setUp(self):
        self.plan = stream.prepare(model_id=codec.MODEL_ID, question="سلام", language="fa")
        self.regular = codec.prepare(model_id=codec.MODEL_ID, question="سلام", language="fa")

    def decode(self, fixture=None):
        return stream.decode_fixture(self.plan, transcript() if fixture is None else fixture)

    def test_fragmented_utf8_crlf_and_cumulative_usage(self):
        for newline in (b"\n", b"\r\n"):
            result = self.decode(transcript(step=3, newline=newline))
            self.assertEqual(result.text, "سلام دنیا")
            self.assertEqual(result.usage, (15, 4))

    def test_exact_stream_binding(self):
        self.assertIs(json.loads(self.plan.body)["stream"], True)
        self.assertIs(json.loads(self.regular.body)["stream"], False)
        self.assertFalse(self.plan.paid_authorized)
        kw = dict(request_id=uuid.uuid4(), actor_id=1)
        with self.assertRaises(LabRefused):
            bind(self.plan, **kw)
        a = bind(self.plan, allow_stream=True, **kw)
        b = bind(self.regular, **kw)
        self.assertNotEqual(a.body_sha256, b.body_sha256)
        self.assertNotEqual(a.binding_sha256, b.binding_sha256)
        with self.assertRaises(LabRefused):
            bind(replace(self.plan, body=self.plan.body+b" "), allow_stream=True, **kw)

    def test_mode_separation(self):
        with self.assertRaises(ProviderUnavailable):
            stream.decode_fixture(self.regular, transcript())
        with self.assertRaises(ProviderUnavailable):
            codec.decode(self.plan, b"{}")
        with self.assertRaises(ProviderUnavailable):
            codec.prepare(model_id=codec.MODEL_ID, question="x", language="en", stream=1)

    def test_identity_and_fallback_refusal(self):
        for modify in (
            lambda e: e[0]["message"].update(model="other"),
            lambda e: e[0]["message"].update(input_transformations=[]),
            lambda e: e[1].update(content_block={"type": "fallback", "text": ""}),
            lambda e: e[-2]["usage"].update(iterations=[]),
        ):
            items = events()
            modify(items)
            with self.assertRaises(ProviderInvalidResponse):
                self.decode(transcript(items))

    def test_order_and_index(self):
        for items in (
            events()[1:], events()[:1]+events(), events()[:5]+events()[6:],
            events()[:5]+[events()[5], events()[5]]+events()[6:],
            events()+[{"type":"ping"}],
        ):
            with self.assertRaises(ProviderInvalidResponse):
                self.decode(transcript(items))
        items = events()
        items[1]["index"] = True
        with self.assertRaises(ProviderInvalidResponse):
            self.decode(transcript(items))

    def test_incomplete_or_interrupted(self):
        for fixture in (transcript(events()[:-1]), transcript(outcome="disconnect"),
                        stream.FixtureTranscript((stream.FixtureChunk(wire()[:-1]),))):
            with self.assertRaises(stream.StreamDisconnected):
                self.decode(fixture)

    def test_timeout_and_cancel(self):
        for outcome, err in (("timeout", ProviderTimeout), ("cancelled", stream.StreamCancelled)):
            with self.assertRaises(err):
                self.decode(transcript(outcome=outcome))
        with self.assertRaises(ProviderTimeout):
            self.decode(stream.FixtureTranscript((stream.FixtureChunk(wire(), stream.IDLE_MS+1),)))
        fixture = transcript()
        with self.assertRaises(ProviderTimeout):
            self.decode(replace(fixture, chunks=tuple(replace(c, elapsed_ms=stream.IDLE_MS)
                                                     for c in fixture.chunks)))

    def test_cumulative_usage_validation(self):
        for change in (
            {"output_tokens":1}, {"output_tokens":True}, {"output_tokens":129},
            {"output_tokens":4, "input_tokens":16}, {"output_tokens":4, "cache_read_input_tokens":1},
            {"output_tokens":4, "server_tool_use":{}}, {"output_tokens":4, "cache_creation_input_tokens":False},
            {},
        ):
            items = events()
            items[-2]["usage"] = change
            with self.assertRaises(ProviderInvalidResponse):
                self.decode(transcript(items))

    def test_stop_reasons_and_error_redaction(self):
        for reason in ("refusal", "tool_use", "pause_turn"):
            items = events()
            items[-2]["delta"]["stop_reason"] = reason
            with self.assertRaises(ProviderInvalidResponse):
                self.decode(transcript(items))
        items = events()
        items[-2]["delta"]["stop_reason"] = "max_tokens"
        with self.assertRaises(ProviderOutputLimited):
            self.decode(transcript(items))
        with self.assertRaises(ProviderUnavailable) as ctx:
            self.decode(transcript([{"type":"error","error":{"type":"overloaded_error","message":"secret-fixture"}}]))
        self.assertNotIn("secret-fixture", str(ctx.exception))

    def test_malformed_sse_duplicate_and_unknown(self):
        for raw in (
            b'event: ping\ndata: {"type":"ping","type":"ping"}\n\n',
            b'event: ping\ndata: {"type":"other"}\n\n',
            b'event: ping\ndata: {"type":"ping","x":NaN}\n\n',
            b'event: ping\ndata: \xff\n\n',
            b'event: ping\ndata: {"type":"ping"}\ndata: {}\n\n',
            b'event: unknown\ndata: {"type":"unknown"}\n\n',
        ):
            with self.assertRaises(ProviderInvalidResponse):
                self.decode(stream.FixtureTranscript((stream.FixtureChunk(raw),)))

    def test_limits_and_unsupported_content(self):
        items = events()
        items[3]["delta"]["text"] = "ا"*2049
        with self.assertRaises(ProviderOutputLimited):
            self.decode(transcript(items))
        with self.assertRaises(ProviderInvalidResponse):
            self.decode(transcript([{"type":"ping"}]*257))
        for fixture in (
            stream.FixtureTranscript((stream.FixtureChunk(b"x"*8193),)),
            stream.FixtureTranscript((stream.FixtureChunk(b"x"),)*1025),
            stream.FixtureTranscript((stream.FixtureChunk(b"x", True),)),
        ):
            with self.assertRaises(ProviderInvalidResponse):
                self.decode(fixture)
        items = events()
        items[3]["delta"] = {"type":"thinking_delta","text":"x"}
        with self.assertRaises(ProviderInvalidResponse):
            self.decode(transcript(items))

    def test_no_terminal_usage_or_empty_output(self):
        items = events()
        items[0]["message"]["usage"]["output_tokens"] = 0
        items[-3]["usage"]["output_tokens"] = 0
        items[-2]["usage"]["output_tokens"] = 0
        with self.assertRaises(ProviderInvalidResponse):
            self.decode(transcript(items))
        items = events()
        for e in items:
            if e["type"] == "content_block_delta":
                e["delta"]["text"] = " "
        with self.assertRaises(ProviderInvalidResponse):
            self.decode(transcript(items))
