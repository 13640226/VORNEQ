"""Bounded text-only Claude SSE codec. No network or provider authorization.

Only the supported protocol subset is accepted; unknown billing fields,
thinking, tools and server fallback are refused rather than under-accounted.
"""
from dataclasses import dataclass
import json

from . import claude_offline as codec
from .exceptions import (
    ProviderContextLimited, ProviderInvalidResponse, ProviderOutputLimited,
    ProviderTimeout, ProviderUnavailable,
)
from .offline_text_contract import TextResult, WirePlan, bounded_utf8, token_count

MAX_STREAM_BYTES = 65536
MAX_EVENT_BYTES = 8192
MAX_EVENTS = 256
MAX_CHUNKS = 1024
MAX_BLOCKS = 8
IDLE_MS = 5000
TOTAL_MS = 30000


class StreamCancelled(ProviderUnavailable):
    code = "stream_cancelled"


class StreamDisconnected(ProviderUnavailable):
    code = "stream_disconnected"


@dataclass(frozen=True)
class FixtureChunk:
    data: bytes
    elapsed_ms: int = 0


@dataclass(frozen=True)
class FixtureTranscript:
    """Static trusted-test input, not a socket, callback or real transport."""
    chunks: tuple[FixtureChunk, ...]
    outcome: str = "complete"


def prepare(**kwargs):
    return codec.prepare(**kwargs, stream=True)


def require_stream(plan):
    if (type(plan) is not WirePlan or plan.provider_id != codec.PROVIDER_ID
            or plan.model_id != codec.MODEL_ID or type(plan.max_output_tokens) is not int
            or not 1 <= plan.max_output_tokens <= codec.OUTPUT_TOKENS
            or not codec.stream_mode(plan)):
        raise ProviderUnavailable("stream plan required")


def _shape(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise ProviderInvalidResponse("invalid stream event shape")


def _usage(value, *, initial, input_tokens, previous_output, maximum):
    _shape(value, ("input_tokens", "output_tokens") if initial else ("output_tokens",),
           ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    for name in ("cache_creation_input_tokens", "cache_read_input_tokens"):
        if name in value and (type(value[name]) is not int or value[name] != 0):
            raise ProviderInvalidResponse("unsupported stream usage category")
    inp = token_count(value.get("input_tokens", input_tokens), codec.MAX_USAGE_INPUT)
    out = token_count(value["output_tokens"], maximum)
    if inp == 0 or (not initial and inp != input_tokens) or out < previous_output:
        raise ProviderInvalidResponse("inconsistent cumulative usage")
    return inp, out


class _Decoder:
    def __init__(self, plan):
        self.plan = plan
        self.phase = "start"
        self.block = None
        self.next_index = 0
        self.parts = []
        self.text_bytes = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.stop_reason = None
        self.events = 0

    def _append(self, text):
        if type(text) is not str or len(text) > codec.OUTPUT_BYTES:
            raise ProviderInvalidResponse("invalid stream text")
        try:
            self.text_bytes += len(text.encode("utf-8"))
        except UnicodeError:
            raise ProviderInvalidResponse("invalid stream text") from None
        if self.text_bytes > codec.OUTPUT_BYTES:
            raise ProviderOutputLimited("stream text limit")
        self.parts.append(text)

    def event(self, name, data):
        self.events += 1
        if self.events > MAX_EVENTS or self.phase == "done":
            raise ProviderInvalidResponse("stream event limit or trailing event")
        if not isinstance(data, dict) or data.get("type") != name:
            raise ProviderInvalidResponse("stream event type mismatch")
        if name == "ping":
            _shape(data, ("type",))
            return
        if name == "error":
            _shape(data, ("type", "error"))
            error = data["error"]
            kind = error.get("type") if isinstance(error, dict) else None
            if kind == "timeout_error":
                raise ProviderTimeout("stream timeout")
            if kind == "request_too_large":
                raise ProviderContextLimited("stream context limit")
            raise ProviderUnavailable("provider stream refused")
        if name == "message_start" and self.phase == "start":
            _shape(data, ("type", "message"))
            msg = data["message"]
            _shape(msg, ("type", "role", "model", "content", "stop_reason", "stop_sequence", "usage"), ("id",))
            if (msg["type"] != "message" or msg["role"] != "assistant"
                    or msg["model"] != self.plan.model_id or msg["content"] != []
                    or msg["stop_reason"] is not None or msg["stop_sequence"] is not None):
                raise ProviderInvalidResponse("invalid stream identity")
            self.input_tokens, self.output_tokens = _usage(
                msg["usage"], initial=True, input_tokens=0, previous_output=0,
                maximum=self.plan.max_output_tokens)
            self.phase = "blocks"
        elif name == "content_block_start" and self.phase == "blocks" and self.block is None:
            _shape(data, ("type", "index", "content_block"))
            if (type(data["index"]) is not int or data["index"] != self.next_index
                    or self.next_index >= MAX_BLOCKS):
                raise ProviderInvalidResponse("invalid block order")
            block = data["content_block"]
            _shape(block, ("type", "text"))
            if block["type"] != "text":
                raise ProviderInvalidResponse("unsupported stream block")
            self.block = self.next_index
            self._append(block["text"])
        elif name in ("content_block_delta", "content_block_stop") and self.phase == "blocks" and self.block is not None:
            _shape(data, ("type", "index", "delta") if name.endswith("_delta") else ("type", "index"))
            if type(data["index"]) is not int or data["index"] != self.block:
                raise ProviderInvalidResponse("invalid block index")
            if name.endswith("_delta"):
                delta = data["delta"]
                _shape(delta, ("type", "text"))
                if delta["type"] != "text_delta":
                    raise ProviderInvalidResponse("unsupported stream delta")
                self._append(delta["text"])
            else:
                self.block = None
                self.next_index += 1
        elif (name == "message_delta" and self.phase in ("blocks", "usage")
              and self.block is None and self.next_index > 0 and self.stop_reason is None):
            _shape(data, ("type", "delta", "usage"))
            delta = data["delta"]
            _shape(delta, ("stop_reason", "stop_sequence"))
            if delta["stop_sequence"] is not None:
                raise ProviderInvalidResponse("unsupported stop sequence")
            self.input_tokens, self.output_tokens = _usage(
                data["usage"], initial=False, input_tokens=self.input_tokens,
                previous_output=self.output_tokens, maximum=self.plan.max_output_tokens)
            reason = delta["stop_reason"]
            if reason == "max_tokens":
                raise ProviderOutputLimited("stream output limit")
            if reason is not None and reason != "end_turn":
                raise ProviderInvalidResponse("unsupported stream stop reason")
            self.stop_reason = reason
            self.phase = "usage"
        elif name == "message_stop" and self.phase == "usage" and self.stop_reason == "end_turn":
            _shape(data, ("type",))
            if self.output_tokens == 0:
                raise ProviderInvalidResponse("missing terminal usage")
            self.phase = "done"
        else:
            raise ProviderInvalidResponse("invalid stream event order")

    def finish(self):
        if self.phase != "done":
            raise StreamDisconnected("incomplete stream")
        return TextResult(bounded_utf8("".join(self.parts), codec.OUTPUT_BYTES),
                          (self.input_tokens, self.output_tokens))


def _event(lines, decoder):
    if len(lines) != 2 or not lines[0].startswith(b"event: ") or not lines[1].startswith(b"data: "):
        raise ProviderInvalidResponse("invalid SSE framing")
    try:
        name = lines[0][7:].decode("ascii")
        data = json.loads(lines[1][6:].decode("utf-8"),
                          object_pairs_hook=codec._unique_pairs, parse_constant=codec._constant)
    except (ValueError, RecursionError):
        raise ProviderInvalidResponse("invalid SSE JSON") from None
    decoder.event(name, data)


def decode_fixture(plan, transcript):
    """Incrementally parse byte chunks and simulated transport failures.

    Timing is supplied by the fixture, not wall-clock I/O. Return nothing until
    EOF, complete terminal usage and message_stop have all been validated.
    """
    require_stream(plan)
    if (type(transcript) is not FixtureTranscript or type(transcript.chunks) is not tuple
            or not 1 <= len(transcript.chunks) <= MAX_CHUNKS
            or type(transcript.outcome) is not str
            or transcript.outcome not in ("complete", "timeout", "cancelled", "disconnect")):
        raise ProviderInvalidResponse("invalid transport fixture")
    decoder = _Decoder(plan)
    buffer = b""
    lines = []
    event_size = total_bytes = elapsed = 0
    for chunk in transcript.chunks:
        if (type(chunk) is not FixtureChunk or type(chunk.data) is not bytes
                or not 1 <= len(chunk.data) <= MAX_EVENT_BYTES
                or type(chunk.elapsed_ms) is not int or chunk.elapsed_ms < 0):
            raise ProviderInvalidResponse("invalid stream chunk")
        elapsed += chunk.elapsed_ms
        if chunk.elapsed_ms > IDLE_MS or elapsed > TOTAL_MS:
            raise ProviderTimeout("stream fixture timeout")
        total_bytes += len(chunk.data)
        if total_bytes > MAX_STREAM_BYTES:
            raise ProviderInvalidResponse("stream wire limit")
        buffer += chunk.data
        while b"\n" in buffer:
            line, buffer = buffer.split(b"\n", 1)
            line = line.removesuffix(b"\r")
            if b"\r" in line:
                raise ProviderInvalidResponse("invalid SSE line ending")
            if line:
                event_size += len(line) + 1
                if event_size > MAX_EVENT_BYTES or len(lines) >= 2:
                    raise ProviderInvalidResponse("stream event size or framing")
                lines.append(line)
            elif lines:
                _event(lines, decoder)
                lines = []
                event_size = 0
            else:
                raise ProviderInvalidResponse("unexpected empty SSE frame")
        if len(buffer) + event_size > MAX_EVENT_BYTES:
            raise ProviderInvalidResponse("stream frame limit")
    if transcript.outcome == "timeout":
        raise ProviderTimeout("stream fixture timeout")
    if transcript.outcome == "cancelled":
        raise StreamCancelled("stream fixture cancelled")
    if transcript.outcome == "disconnect" or buffer or lines:
        raise StreamDisconnected("stream fixture interrupted")
    return decoder.finish()
