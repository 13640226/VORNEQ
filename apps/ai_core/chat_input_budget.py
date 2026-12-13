"""Global-chat input budget (V7-02: from the central model limit policy).

UTF-8 bytes are a conservative token-cost proxy, not exact model tokenization.
The existing ledger still reserves against the actual serialized provider
payload and max_output_tokens. No provider, citation or output gate changes.
"""
from dataclasses import dataclass

from apps.ai_core.model_limits import LEGACY_MESSAGE_CHARS, LEGACY_REQUEST_BYTES, PILOT_MAX_INPUT_TOKENS


@dataclass(frozen=True)
class InputBudget:
    question_chars: int = LEGACY_MESSAGE_CHARS
    question_utf8_bytes: int = 0
    body_bytes: int = LEGACY_REQUEST_BYTES

    def accepts(self, question):
        if not isinstance(question, str) or len(question) > self.question_chars:
            return False
        try:
            size = len(question.encode("utf-8"))
        except UnicodeEncodeError:
            return False
        return not self.question_utf8_bytes or size <= self.question_utf8_bytes

    def screen_question(self, question):
        """Recheck the active budget at dispatch, including redaction expansion."""
        from apps.ai_core.sanitization import UnsafePrompt, screen_and_redact
        if not self.accepts(question):
            raise UnsafePrompt("input exceeds current budget")
        clean = screen_and_redact(question, limit=self.question_chars)
        if not self.accepts(clean):
            raise UnsafePrompt("screened input exceeds current budget")
        return clean


LEGACY = InputBudget()
# Historische Pilot-Obergrenze; V7-02: größere Budgets nur mit Kontextfenster
# über ``apps.ai_core.model_limits`` (zentrale Policy).
MAX_PILOT_BUDGET = PILOT_MAX_INPUT_TOKENS


def global_budget():
    """Invalid/absent configuration never widens access or limits.

    V7-02: delegiert an die zentrale, modellabhängige Policy
    (``model_limits.chat_limits``); ``LEGACY`` bleibt der Fallback.
    """
    from apps.ai_core.model_limits import chat_limits
    limits = chat_limits()
    if not limits.widened_input:
        return LEGACY
    return InputBudget(limits.max_message_characters, limits.max_input_tokens, limits.max_request_bytes)
