"""R2 independent contract invariants. No live dispatch or durable evidence claims."""
from collections import deque
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from django.test import SimpleTestCase

from apps.ai_core.media_contracts import fin12_states as f
from apps.ai_core.media_contracts import identity as i
from apps.ai_core.media_contracts import pricing as p
from apps.ai_core.media_contracts import rights as r
from apps.ai_core.media_contracts import tariff as t
from apps.ai_core.media_contracts import capability as c
from apps.ai_core.media_contracts import text_policy as u
from apps.ai_core.media_contracts.catalog import CONTRACTS, synthetic_tariff
from apps.ai_core.media_contracts.errors import (
    ContractViolation, IdempotencyConflict, PricingRejected, RightsDenied,
    TariffRejected, TextRejected, TransitionDenied,
)
from apps.ai_core.provider_registry import Modality

NOW = datetime(2026, 12, 5, 12, tzinfo=timezone.utc)


class R2PrimitiveTests(SimpleTestCase):
    def test_quarantine_reconciliation_never_publishes(self):
        state = f.transition(f.S.QUARANTINED_RESULT, f.E.SETTLE_OVER_RESERVE)
        self.assertIs(state, f.S.RECONCILIATION_WITHHELD)
        state = f.transition(state, f.E.RECONCILED)
        self.assertIs(state, f.S.SETTLED_WITHHELD)
        with self.assertRaises(TransitionDenied):
            f.transition(state, f.E.PUBLISH)
        self.assertIs(f.transition(f.S.RECONCILIATION_REQUIRED, f.E.RECONCILED), f.S.SETTLED)

    def test_exhaustive_reachable_state_graph(self):
        # Exhaust the finite product of state and path-history flags, including
        # uncertain recovery; no sample depth or arbitrary path cutoff.
        start = (f.S.VALIDATED, False, False, False, False)
        queue, seen, edges = deque([start]), {start}, set()
        while queue:
            state, reserved, intent, invalid, valid = queue.popleft()
            if state is f.S.PUBLISHED_PRIVATE:
                self.assertTrue(reserved and intent and valid)
                self.assertFalse(invalid)
            if invalid:
                self.assertIn(state, {f.S.QUARANTINED_RESULT, f.S.RECONCILIATION_WITHHELD,
                                      f.S.SETTLED_WITHHELD})
            for event in f.E:
                try:
                    nxt = f.transition(state, event, reservation_held=reserved)
                except TransitionDenied:
                    continue
                edges.add((state, event, nxt))
                if nxt is f.S.DISPATCH_INTENT:
                    self.assertTrue(reserved)
                item = (nxt, reserved or event is f.E.RESERVED,
                        intent or event is f.E.INTENT_RECORDED,
                        invalid or event is f.E.RESULT_INVALID,
                        valid or event is f.E.RESULT_VALID)
                if item not in seen:
                    seen.add(item)
                    queue.append(item)
        self.assertEqual({state for state, *_ in seen}, set(f.S))
        self.assertEqual(edges, {(state, event, target)
                                for (state, event), target in f.TRANSITIONS.items()})
        print("MMF_R2_GRAPH", len(seen), len(edges), len(f.S), len(f.E))

    def test_transition_table_is_immutable(self):
        with self.assertRaises(TypeError):
            f.TRANSITIONS[(f.S.QUARANTINED_RESULT, f.E.PUBLISH)] = f.S.PUBLISHED_PRIVATE

    def test_conflicting_inventory_before_or_after_match(self):
        key, other = i.IdempotencyKey(1, uuid4()), i.IdempotencyKey(2, uuid4())
        a, b = "a" * 64, "b" * 64
        for rows in ([(key, a), (key, b)], [(key, b), (key, a)],
                     [(key, a), (other, a), (other, b)]):
            with self.subTest(rows=rows), self.assertRaises(IdempotencyConflict):
                i.classify(rows, key, a)
        with self.assertRaises(ContractViolation):
            i.classify([(key, a), ("bad",)], key, a)
        self.assertIs(i.classify([(key, a), (key, a)], key, a), i.Admission.SAME_REQUEST)

    def _pin(self, tariff, **extra):
        args = dict(tariff_id=tariff.tariff_id, version=tariff.version,
                    pinned_digest=tariff.digest, provider_id=tariff.provider_id,
                    model_id=tariff.model_id, operation=tariff.operation,
                    now=NOW, external=False, model_version="synthetic-1")
        args.update(extra)
        return t.require_usable(tariff, **args)

    def test_future_and_untrusted_tariff_rejected(self):
        base = synthetic_tariff("chat")
        for change in ({"verified_at": NOW + timedelta(seconds=1)},
                       {"source_ref": "unverified"}, {"currency": "EUR"},
                       {"model_version": "synthetic-2"}):
            with self.subTest(change=change), self.assertRaises(TariffRejected):
                self._pin(replace(base, **change))
        for args in ({"version": True}, {"external": True}, {"external": 0}):
            with self.subTest(args=args), self.assertRaises(TariffRejected):
                self._pin(base, **args)
        self.assertIs(self._pin(replace(base, verified_at=NOW)).status, t.TariffStatus.APPROVED)

    def test_currency_format(self):
        for value in ("U12", "12A", "usd", "US", "USDD"):
            with self.subTest(value=value), self.assertRaises(TariffRejected):
                replace(synthetic_tariff("chat"), currency=value)

    def test_rounded_quantity_overflow(self):
        for numerator in (0, 1):
            with self.assertRaises(PricingRejected):
                p.PricingComponent(p.PricingUnit.IMAGE, numerator, p.MAX_MICRO, 2).cost(p.MAX_MICRO)
        self.assertEqual(p.PricingComponent(p.PricingUnit.IMAGE, 0, 1, 1).cost(p.MAX_MICRO), 0)
        self.assertIs(p.settle(5, 6).outcome, p.SettlementOutcome.RECONCILIATION_REQUIRED)

    def test_contract_shapes_rejected(self):
        base = CONTRACTS["chat"]
        for change in (
            {"outputs": (c.OutputSlot("result", Modality.TEXT, -1),)},
            {"outputs": (c.OutputSlot("result", Modality.TEXT, True),)},
            {"outputs": (base.outputs[0], base.outputs[0])},
            {"allowed_models": frozenset({"not-a-pair"})},
            {"allowed_models": frozenset({("provider", 1)})},
            {"inputs": (object(),)},
            {"instruction": c.InstructionPolicy(c.InstructionMode.REQUIRED, True)},
            {"parameters": (c.ParamSpec("n", int, 5, 1),)},
            {"parameters": (c.ParamSpec("n", int), c.ParamSpec("n", int))},
            {"voice_required": 1},
        ):
            with self.subTest(change=change), self.assertRaises(ContractViolation):
                replace(base, **change)

    def test_rights_exact_asset_version_and_nonzero_ids(self):
        aid = uuid4()
        grant = r.RightsGrant(uuid4(), 1, 1, aid, "a"*64, frozenset({r.Purpose.ANALYZE}),
                              r.RightsBasis.OWNER, NOW, asset_version=2)
        args = dict(actor_ref=1, asset_id=aid, asset_version_digest="a"*64,
                    asset_version=2, purpose=r.Purpose.ANALYZE, now=NOW)
        self.assertIs(r.check_asset_grant(grant, **args), grant)
        for bad in (replace(grant, grant_id=UUID(int=0)), replace(grant, asset_version=1),
                    replace(grant, asset_version=True)):
            with self.assertRaises(RightsDenied):
                r.check_asset_grant(bad, **args)
        with self.assertRaises(RightsDenied):
            r.check_asset_grant(grant, **dict(args, actor_ref=True))

    def test_unicode_positive_controls(self):
        self.assertEqual(u.normalize_text("a"+chr(0x200c)+"b", max_bytes=8), "a"+chr(0x200c)+"b")
        for cp in (0x202e, 0x7f, 0x85):
            with self.assertRaises(TextRejected):
                u.normalize_text("a"+chr(cp)+"b", max_bytes=8)
