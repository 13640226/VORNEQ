"""Wrap a model provider with the shared prepaid ledger: reserve -> call -> settle.

The reservation happens immediately before the (single, max_retries=0)
provider call; retrieval-only paths (insufficient evidence) cost nothing.
"""
import itertools
from .r3e_disposable_guard import require_disposable
import logging

from apps.ai_core.providers.exceptions import GatewayError
from apps.ai_core.providers.openai_responses import build_request_payload, build_request_payload_v2, build_knowledge_payload
from apps.ai_ledger import service as ledger
from apps.ai_ledger.call_authorization import authorized_paid_call
from apps.ai_ledger import production_pilot
from django.conf import settings

_logger = logging.getLogger(__name__)


class BudgetedProvider:
    def __init__(self, inner, *, actor_id: int):
        require_disposable()
        self.inner = inner
        self.actor_id = actor_id
        self.last_reservation = None
        self.last_settlement = None

    def _begin_attempt(self):
        # A failed new admission must never expose an earlier reservation or result.
        self.last_reservation = None
        self.last_settlement = None

    def _record_settlement(self, reservation, state, outcome, *, stream=False, release=False):
        # An acknowledgement is not proof of provider usage or a new authority receipt.
        accepted = ("released",) if release else ("finalized", "uncertain")
        self.last_settlement = state if type(state) is str and state in accepted else "unacknowledged"
        if self.last_settlement == "unacknowledged":
            event = "ai_stream_ledger_settlement_unacknowledged" if stream else "ai_text_ledger_settlement_unacknowledged"
            _logger.warning("%s reservation=%s outcome=%s", event, reservation.id, outcome[:40])

    def generate(self, *, question, language, sources, prior_turns=(), mode="grounded", reservation_id=None):
        self._begin_attempt()
        # The reservation covers the exact payload, including conversation context.
        if mode not in ("grounded", "sectioned"):
            raise ValueError("unsupported response mode")
        builder = build_request_payload_v2 if mode == "sectioned" else build_request_payload
        payload = builder(question, language, sources,
                          compact_sources=(getattr(self.inner, "compact_sources", False) is True),
                          prior_turns=prior_turns)
        # Ledger reserves full effective instructions, including language/V3 guidance.
        # Probe the declared provider class, not arbitrary instance attributes:
        # MagicMock dynamically invents callable attributes (including a
        # nonexistent instructions_for), which would undercount reserved bytes.
        effective = getattr(type(self.inner), "instructions_for", None)
        instructions = ((effective(self.inner, question, language, mode=mode)
                         if mode == "sectioned" else effective(self.inner, question, language))
                        if callable(effective) else getattr(self.inner, "instructions", ""))
        input_bytes = len(instructions.encode("utf-8")) + len(payload.encode("utf-8"))
        check_context = getattr(type(self.inner), "check_context_budget", None)
        if callable(check_context):
            check_context(self.inner, input_bytes)
        reservation = ledger.reserve(actor_id=self.actor_id, model=self.inner.model,
                                     input_bytes=input_bytes,
                                     max_output_tokens=self.inner.max_output_tokens,
                                     **({"reservation_id": reservation_id} if reservation_id is not None else {}))
        self.last_reservation = reservation
        self.inner.last_usage = None
        try:
            extra = {"prior_turns": prior_turns} if prior_turns else {}
            if mode == "sectioned":
                extra["mode"] = mode
            with authorized_paid_call(reservation, kind="text"):
                output = self.inner.generate(question=question, language=language, sources=sources, **extra)
        except GatewayError as exc:
            outcome = type(exc).__name__
            state = ledger.settle(reservation, usage=getattr(self.inner, "last_usage", None), outcome=outcome)
            self._record_settlement(reservation, state, outcome)
            raise
        except BaseException:
            state = ledger.settle(reservation, usage=None, outcome="unexpected_error")
            self._record_settlement(reservation, state, "unexpected_error")
            raise
        state = ledger.settle(reservation, usage=getattr(self.inner, "last_usage", None), outcome="completed")
        self._record_settlement(reservation, state, "completed")
        return output


    def generate_knowledge(self, *, question, language, prior_turns=(), reservation_id=None):
        self._begin_attempt()
        pilot_active = (getattr(settings, "VORNEQ_ENV", None) == "production"
                        and production_pilot.configured())
        if pilot_active and prior_turns:
            raise ledger.LedgerUnavailable("pilot requires an empty history")
        payload = build_knowledge_payload(question, language, prior_turns=prior_turns)
        instructions = self.inner.knowledge_instructions(language)
        input_bytes = len(instructions.encode("utf-8")) + len(payload.encode("utf-8"))
        self.inner.check_context_budget(input_bytes)
        if pilot_active and reservation_id is not None:
            raise ledger.LedgerUnavailable("pilot reservation identity is authority-issued")
        pilot = {"reservation_id": reservation_id} if reservation_id is not None else {}
        if pilot_active:
            pilot["pilot_payload_sha256"] = production_pilot.payload_digest(instructions, payload)
        reservation = ledger.reserve(actor_id=self.actor_id, model=self.inner.model,
                                     input_bytes=input_bytes,
                                     max_output_tokens=self.inner.max_output_tokens, **pilot)
        self.last_reservation = reservation
        self.inner.last_usage = None
        try:
            with authorized_paid_call(reservation, kind="text"):
                result = self.inner.generate_knowledge(
                    question=question, language=language, prior_turns=prior_turns)
        except GatewayError as exc:
            outcome = type(exc).__name__
            state = ledger.settle(reservation, usage=self.inner.last_usage, outcome=outcome)
            self._record_settlement(reservation, state, outcome)
            raise
        except BaseException:
            state = ledger.settle(reservation, usage=None, outcome="unexpected_error")
            self._record_settlement(reservation, state, "unexpected_error")
            raise
        state = ledger.settle(reservation, usage=self.inner.last_usage, outcome="completed")
        self._record_settlement(reservation, state, "completed")
        return result


    def stream_knowledge(self, *, question, language, prior_turns=(), reservation_id=None):
        """V7-03: reserve -> EIN gestreamter Aufruf -> settle (Generator).

        * Reservierung (Worst Case: Eingabe-Bytes + ``max_output_tokens``) VOR dem Aufruf.
        * Die Aufruffreigabe (``authorized_paid_call``) gilt nur für den ersten Schritt
          des inneren Generators, in dem der SDK-Client entsteht und die Anfrage
          gesendet wird – nicht während der Generator pausiert.
        * Abrechnung genau einmal im ``finally``: mit Usage -> FINALIZED; ohne Usage
          (Stop, Verbindungsabbruch, Timeout) -> UNCERTAIN (volle Reservierung, nie 0);
          nachweislich nicht gesendet -> ``release``.
        """
        self._begin_attempt()
        payload = build_knowledge_payload(question, language, prior_turns=prior_turns)
        instructions = self.inner.stream_knowledge_instructions(language)
        input_bytes = len(instructions.encode("utf-8")) + len(payload.encode("utf-8"))
        self.inner.check_context_budget(input_bytes)
        # V7-03.1a: optionale, vorab dauerhaft vermerkte Korrelations-ID (Crash-Fenster).
        extra = {"reservation_id": reservation_id} if reservation_id is not None else {}
        reservation = ledger.reserve(actor_id=self.actor_id, model=self.inner.model,
                                     input_bytes=input_bytes, max_output_tokens=self.inner.max_output_tokens,
                                     **extra)
        self.last_reservation = reservation
        self.inner.last_usage = None
        outcome = "interrupted"
        inner = None
        try:
            inner = self.inner.stream_knowledge(question=question, language=language, prior_turns=prior_turns)
            with authorized_paid_call(reservation, kind="text"):
                first = next(inner)
            for item in itertools.chain((first,), inner):
                if item[0] == "final":
                    outcome = "completed" if item[1].status == "completed" else item[1].status
                yield item
        except GatewayError as exc:
            outcome = type(exc).__name__
            raise
        except GeneratorExit:
            if outcome == "interrupted":
                outcome = "stream_closed"
            raise
        except StopIteration:
            outcome = "stream_ended"
        except BaseException:
            outcome = "unexpected_error"
            raise
        finally:
            # COR-04: genau EINE Abrechnung je Reservierung, unabhängig vom
            # Antwortstatus der Nachricht. Schließen des Provider-Streams darf die
            # Abrechnung nie verhindern.
            try:
                if inner is not None:
                    inner.close()
            finally:
                not_sent = getattr(self.inner, "request_sent", True) is False
                if not_sent:
                    # 3) nachweislich nicht gesendet -> Reservierung freigeben
                    state = ledger.release(reservation, reason="not_sent")
                else:
                    # 1) Usage bekannt -> FINALIZED (auch nach Stop/Abbruch);
                    # 2) gesendet, Usage unbekannt -> UNCERTAIN (nie 0)
                    state = ledger.settle(reservation, usage=self.inner.last_usage, outcome=outcome[:40])
                # V7-03.1a: Abrechnungszustand für die Job-Bindung (unabhängig vom Job-Status).
                self._record_settlement(reservation, state, outcome, stream=True, release=not_sent)
