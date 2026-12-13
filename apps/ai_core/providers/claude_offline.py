"""AI-10-03: Claude Messages wire codec, offline fixtures ONLY.

No transport, SDK, credentials, registry activation, routing or Ledger access.
Not a GroundedProvider: external text must not bypass citation validation.
"""
import json

from apps.ai_core.sanitization import UnsafePrompt, screen_and_redact

from .exceptions import (ProviderContextLimited, ProviderInvalidResponse,
                         ProviderOutputLimited, ProviderTimeout, ProviderUnavailable)
from .offline_text_contract import WirePlan, TextResult, bounded_utf8, token_count

PROVIDER_ID = "anthropic-text"
# Documented candidate, NOT a registered or authorized production model.
MODEL_ID = "claude-sonnet-5-5"
INPUT_BYTES = 200
OUTPUT_TOKENS = 128
OUTPUT_BYTES = 4096
MAX_WIRE_BYTES = 16384
# Fixture bounds only, not a production tokenizer or verified billing estimate.
MAX_USAGE_INPUT = 8192
SYSTEM = "Answer in the requested language. Do not claim verification or cite sources."
LANGUAGES = frozenset({"fa", "de", "en"})


def prepare(*, model_id, question, language, max_output_tokens=OUTPUT_TOKENS, stream=False):
    if type(stream) is not bool:
        raise ProviderUnavailable("invalid offline stream mode")
    if model_id != MODEL_ID or not isinstance(language, str) or language not in LANGUAGES:
        raise ProviderUnavailable("unsupported offline model or language")
    if type(max_output_tokens) is not int or not 1 <= max_output_tokens <= OUTPUT_TOKENS:
        raise ProviderUnavailable("unsupported offline output limit")
    question = bounded_utf8(question, INPUT_BYTES, ProviderUnavailable)
    try:
        question = screen_and_redact(question, limit=INPUT_BYTES)
    except UnsafePrompt:
        raise ProviderUnavailable("unsafe offline input") from None
    question = bounded_utf8(question, INPUT_BYTES, ProviderUnavailable)
    body = json.dumps({
        "model": MODEL_ID, "max_tokens": max_output_tokens,
        "system": SYSTEM + " Language: " + language,
        "messages": [{"role": "user", "content": question}],
        "stream": stream,
    }, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return WirePlan(PROVIDER_ID, MODEL_ID, body, max_output_tokens)


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProviderInvalidResponse("duplicate JSON field")
        result[key] = value
    return result


def _constant(_value):
    raise ProviderInvalidResponse("invalid JSON constant")


def stream_mode(plan):
    """Read the exact serialized mode; canonical validation is the ledger boundary."""
    try:
        if type(plan) is not WirePlan or type(plan.body) is not bytes or len(plan.body) > 4096:
            raise ValueError
        mode = json.loads(plan.body)["stream"]
        if type(mode) is not bool:
            raise ValueError
        return mode
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ProviderUnavailable("invalid offline stream mode") from None


def decode(plan, raw):
    if stream_mode(plan):
        raise ProviderUnavailable("stream plan requires streaming decoder")
    if (type(plan) is not WirePlan or plan.provider_id != PROVIDER_ID
            or plan.model_id != MODEL_ID or type(plan.max_output_tokens) is not int
            or not 1 <= plan.max_output_tokens <= OUTPUT_TOKENS):
        raise ProviderUnavailable("invalid offline plan")
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_WIRE_BYTES:
        raise ProviderInvalidResponse("invalid response size")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs,
                          parse_constant=_constant)
    except (ValueError, RecursionError):
        raise ProviderInvalidResponse("invalid response JSON") from None
    if not isinstance(data, dict):
        raise ProviderInvalidResponse("invalid response object")
    if data.get("type") == "error":
        error = data.get("error")
        kind = error.get("type") if isinstance(error, dict) else None
        # Never pass upstream messages, headers or IDs to the caller.
        if kind == "timeout_error":
            raise ProviderTimeout("provider timeout")
        if kind == "request_too_large":
            raise ProviderContextLimited("provider context limit")
        raise ProviderUnavailable("provider refused request")
    if data.keys() - {"id", "type", "role", "model", "stop_reason", "stop_sequence", "content", "usage"}:
        raise ProviderInvalidResponse("unsupported response field")
    if (data.get("type") != "message" or data.get("role") != "assistant"
            or data.get("model") != plan.model_id):
        raise ProviderInvalidResponse("unexpected response identity")
    if data.get("stop_reason") == "max_tokens":
        raise ProviderOutputLimited("provider output limit")
    if data.get("stop_reason") != "end_turn":
        raise ProviderInvalidResponse("unsupported stop reason")
    blocks = data.get("content")
    if (not isinstance(blocks, list) or not 1 <= len(blocks) <= 8
            or any(not isinstance(b, dict) or set(b) != {"type", "text"}
                   or b["type"] != "text" for b in blocks)):
        raise ProviderInvalidResponse("unsupported content block")
    text = "".join(bounded_utf8(b["text"], OUTPUT_BYTES) for b in blocks)
    text = bounded_utf8(text, OUTPUT_BYTES)
    usage = data.get("usage")
    # Cache, server tools, fallback and additional billing categories are not
    # supported by the current ledger. Reject rather than under-account.
    if not isinstance(usage, dict) or not {"input_tokens", "output_tokens"} <= usage.keys():
        raise ProviderInvalidResponse("missing usage")
    for key in usage.keys() - {"input_tokens", "output_tokens"}:
        if key not in {"cache_creation_input_tokens", "cache_read_input_tokens"} or type(usage[key]) is not int or usage[key] != 0:
            raise ProviderInvalidResponse("unsupported usage category")
    inp = token_count(usage["input_tokens"], MAX_USAGE_INPUT)
    out = token_count(usage["output_tokens"], plan.max_output_tokens)
    if inp == 0 or out == 0:
        raise ProviderInvalidResponse("inconsistent usage")
    return TextResult(text, (inp, out))
