"""MM-01-FIX pure contract units: pricing, tariff, identity, text, rights, FIN12."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from django.test import SimpleTestCase

from apps.ai_core.media_contracts import fin12_states as fin
from apps.ai_core.media_contracts.capability import (
    CapabilityContract, ExecutionClass, InputSlot, InstructionMode, InstructionPolicy,
    OutputSlot, assert_dispatch_allowed,
)
from apps.ai_core.media_contracts.catalog import CONTRACTS, PROVIDER_V2, REGISTRY_V2, synthetic_tariff
from apps.ai_core.media_contracts.errors import (
    ContractViolation, ExternalDispatchDenied, IdempotencyConflict, PricingRejected,
    RightsDenied, TariffRejected, TextRejected, TransitionDenied,
)
from apps.ai_core.media_contracts.identity import (
    REQUEST_DOMAIN, Admission, IdempotencyKey, canonical_bytes, classify, digest,
)
from apps.ai_core.media_contracts.pricing import (
    MAX_MICRO, PricingComponent, PricingUnit as U, SettlementOutcome, settle, total_cost,
)
from apps.ai_core.media_contracts.rights import (
    CatalogVoice, Purpose, RightsBasis, RightsGrant, VoiceConsent, check_asset_grant, check_voice,
)
from apps.ai_core.media_contracts.tariff import TariffStatus, require_usable
from apps.ai_core.media_contracts.text_policy import normalize_text
from apps.ai_core.multimodal_lab import OPERATIONS
from apps.ai_core.provider_registry import CATALOG, Capability, Modality, RegistryError

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
DIGEST = "a" * 64


class PricingTests(SimpleTestCase):
    def test_increment_and_rounding(self):
        c = PricingComponent(U.MILLISECOND_IN, 1, 100, 1000)   # billed per started second
        self.assertEqual(c.cost(0), 0)
        self.assertEqual(c.cost(1), 10)        # 1 ms -> 1000 ms billed -> 10 micro
        self.assertEqual(c.cost(1000), 10)
        self.assertEqual(c.cost(1001), 20)
        self.assertEqual(PricingComponent(U.TOKEN_OUT, 3, 1000).cost(1), 1)  # ceil(3/1000)

    def test_multi_component_total(self):
        comps = (PricingComponent(U.TOKEN_IN, 1, 1000), PricingComponent(U.TOKEN_OUT, 3, 1000))
        self.assertEqual(total_cost(comps, {U.TOKEN_IN: 2000, U.TOKEN_OUT: 1000}), 5)

    def test_invalid_values(self):
        for bad in (True, -1, 1.0, Decimal("1"), "1", None, MAX_MICRO + 1):
            with self.subTest(bad=bad), self.assertRaises(PricingRejected):
                PricingComponent(U.TOKEN_IN, 1, 1).cost(bad)
        for kwargs in ({"numerator": True}, {"denominator": 0}, {"billing_increment": 0},
                       {"numerator": -1}, {"unit": "token_in"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(PricingRejected):
                PricingComponent(**{"unit": U.TOKEN_IN, "numerator": 1, "denominator": 1, **kwargs})

    def test_overflow(self):
        with self.assertRaises(PricingRejected):
            PricingComponent(U.TOKEN_IN, MAX_MICRO, 1).cost(2)
        comps = (PricingComponent(U.TOKEN_IN, MAX_MICRO, 1), PricingComponent(U.TOKEN_OUT, 1, 1))
        with self.assertRaises(PricingRejected):
            total_cost(comps, {U.TOKEN_IN: 1, U.TOKEN_OUT: 1})

    def test_unit_mismatch(self):
        comps = (PricingComponent(U.TOKEN_IN, 1, 1),)
        for q in ({}, {U.TOKEN_IN: 1, U.TOKEN_OUT: 1}, {"token_in": 1}, [(U.TOKEN_IN, 1)]):
            with self.subTest(q=q), self.assertRaises(PricingRejected):
                total_cost(comps, q)
        with self.assertRaises(PricingRejected):
            total_cost(comps * 2, {U.TOKEN_IN: 1})

    def test_settlement_never_caps(self):
        self.assertEqual(settle(100, 40).release_micro, 60)
        over = settle(100, 101)
        self.assertIs(over.outcome, SettlementOutcome.RECONCILIATION_REQUIRED)
        self.assertEqual(over.release_micro, 0)
        with self.assertRaises(PricingRejected):
            settle(100, True)


class TariffTests(SimpleTestCase):
    def pin(self, t, **over):
        args = dict(tariff_id=t.tariff_id, version=t.version, pinned_digest=t.digest,
                    provider_id=t.provider_id, model_id=t.model_id, operation=t.operation,
                    now=NOW, external=False)
        args.update(over)
        return require_usable(t, **args)

    def test_pinned_and_usable(self):
        t = synthetic_tariff("chat")
        self.assertIs(self.pin(t), t)
        self.assertEqual(t.digest, synthetic_tariff("chat").digest)

    def test_digest_binds_every_field(self):
        t = synthetic_tariff("chat")
        for change in ({"version": 2}, {"model_version": "synthetic-2"}, {"currency": "EUR"},
                       {"components": t.components[:1] + (PricingComponent(U.TOKEN_OUT, 4, 1000),)}):
            with self.subTest(change=change):
                self.assertNotEqual(replace(t, **change).digest, t.digest)

    def test_rejections(self):
        t = synthetic_tariff("chat")
        cases = [
            ({"pinned_digest": "b" * 64}, t), ({"version": 2}, t), ({"operation": "image_generate"}, t),
            ({"model_id": "mm-vision-1"}, t), ({"now": NOW.replace(tzinfo=None)}, t),
            ({"now": datetime(2025, 1, 1, tzinfo=timezone.utc)}, t), ({"external": True}, t),
        ]
        for over, tariff in cases:
            with self.subTest(over=over), self.assertRaises(TariffRejected):
                self.pin(tariff, **over)
        for status in (TariffStatus.DRAFT, TariffStatus.VERIFIED, TariffStatus.RETIRED):
            st = synthetic_tariff("chat", status=status)
            with self.subTest(status=status), self.assertRaises(TariffRejected):
                self.pin(st)
        expired = synthetic_tariff("chat", effective_until=NOW)   # half-open window
        with self.assertRaises(TariffRejected):
            self.pin(expired)
        t = synthetic_tariff("chat")
        with self.assertRaises(TariffRejected):
            require_usable(None, tariff_id=t.tariff_id, version=1, pinned_digest=t.digest,
                           provider_id=t.provider_id, model_id=t.model_id, operation="chat",
                           now=NOW, external=False)

    def test_invalid_construction(self):
        t = synthetic_tariff("chat")
        for change in ({"version": 0}, {"version": True}, {"currency": "usd"}, {"components": ()},
                       {"components": t.components * 2}, {"effective_from": datetime(2026, 1, 1)},
                       {"effective_until": t.effective_from}, {"verified_at": None},
                       {"rounding": "floor"}, {"tariff_id": " x"}, {"status": "approved"}):
            with self.subTest(change=change), self.assertRaises(TariffRejected):
                replace(t, **change)


class IdentityTests(SimpleTestCase):
    def test_canonical_stable_and_typed(self):
        composed, decomposed = chr(0xE9), "e" + chr(0x301)
        a = {"b": 1, "a": [UUID(int=1), NOW, composed]}
        b = {"a": [UUID(int=1), NOW.astimezone(timezone(timedelta(hours=1))), decomposed], "b": 1}
        self.assertEqual(canonical_bytes(a), canonical_bytes(b))   # NFC + UTC
        for bad in (1.0, Decimal("1"), b"x", {1: "x"}, datetime(2026, 1, 1), object(),
                    frozenset({1}), "\ud800"):
            with self.subTest(bad=bad), self.assertRaises(ContractViolation):
                canonical_bytes({"v": bad})
        with self.assertRaises(ContractViolation):
            digest({"a": 1}, domain=b"")
        self.assertNotEqual(digest({"a": 1}, domain=REQUEST_DOMAIN), digest({"a": 1}, domain=b"x"))
        self.assertNotEqual(canonical_bytes({"v": True}), canonical_bytes({"v": 1}))

    def test_idempotency_classification(self):
        k1, k2 = IdempotencyKey(1, uuid4()), IdempotencyKey(1, uuid4())
        fp, fp2 = "a" * 64, "b" * 64
        self.assertIs(classify((), k1, fp), Admission.NEW)
        self.assertIs(classify([(k1, fp)], k1, fp), Admission.SAME_REQUEST)
        self.assertIs(classify([(k1, fp)], k2, fp), Admission.POSSIBLE_DUPLICATE)
        self.assertIs(classify([(IdempotencyKey(2, uuid4()), fp)], k2, fp), Admission.NEW)
        with self.assertRaises(IdempotencyConflict):
            classify([(k1, fp)], k1, fp2)
        for bad in ((0, uuid4()), (True, uuid4()), (1, UUID(int=0)), (1, "uuid")):
            with self.subTest(bad=bad), self.assertRaises(ContractViolation):
                IdempotencyKey(*bad)
        with self.assertRaises(ContractViolation):
            classify((), k1, "A" * 64)


class TextPolicyTests(SimpleTestCase):
    def test_persian_allowed_and_nfc(self):
        zwnj = chr(0x200C)
        persian = "".join(map(chr, (0x0645, 0x06CC))) + chr(0x200C) + "".join(map(chr, (0x062E, 0x0648, 0x0627, 0x0647, 0x0645)))
        text = persian + chr(0x200F) + chr(10) + "ok"
        self.assertEqual(normalize_text(text, max_bytes=200), text)
        self.assertEqual(normalize_text("e" + chr(0x301), max_bytes=8), chr(0xE9))

    def test_rejected(self):
        for cp in (0x202E, 0x202A, 0x2066, 0x2069, 0x0000, 0x000D, 0x007F, 0x0085, 0xFEFF,
                   0xE000, 0xFFFF, 0xFDD0):
            with self.subTest(cp=hex(cp)), self.assertRaises(TextRejected):
                normalize_text("a" + chr(cp) + "b", max_bytes=64)
        for bad in (b"x", None, 1, "\ud800"):
            with self.subTest(bad=bad), self.assertRaises(TextRejected):
                normalize_text(bad, max_bytes=64)
        with self.assertRaises(TextRejected):
            normalize_text(chr(0x0645) * 3, max_bytes=5)    # 6 UTF-8 bytes


class RightsTests(SimpleTestCase):
    def grant(self, **over):
        base = dict(grant_id=uuid4(), version=1, actor_ref=1, asset_id=UUID(int=7),
                    asset_version_digest=DIGEST, purposes=frozenset({Purpose.ANALYZE}),
                    basis=RightsBasis.OWNER, valid_from=NOW - timedelta(days=1))
        base.update(over)
        return RightsGrant(**base)

    def check(self, grant, **over):
        args = dict(actor_ref=1, asset_id=UUID(int=7), asset_version_digest=DIGEST,
                    purpose=Purpose.ANALYZE, now=NOW)
        args.update(over)
        return check_asset_grant(grant, **args)

    def test_valid_grant(self):
        g = self.grant()
        self.assertIs(self.check(g), g)

    def test_grant_denials(self):
        cases = [
            (self.grant(), {"purpose": Purpose.TRANSFORM}),
            (self.grant(), {"actor_ref": 2}),
            (self.grant(actor_ref=True), {}),
            (self.grant(), {"asset_id": UUID(int=8)}),
            (self.grant(), {"asset_version_digest": "b" * 64}),
            (self.grant(valid_until=NOW), {}),
            (self.grant(valid_from=NOW + timedelta(seconds=1)), {}),
            (self.grant(revoked_at=NOW), {}),
            (self.grant(), {"now": NOW.replace(tzinfo=None)}),
            (self.grant(purposes={Purpose.ANALYZE}), {}),
            (self.grant(asset_version_digest="x"), {}),
            ("grant", {}),
        ]
        for grant, over in cases:
            with self.subTest(over=over), self.assertRaises(RightsDenied):
                self.check(grant, **over)

    def test_voice(self):
        req = uuid4()
        consent = VoiceConsent(uuid4(), 1, "subject-1", "voice-a", 1,
                               frozenset({Purpose.GENERATE_VOICE}), NOW - timedelta(days=1))
        self.assertIs(check_voice(consent, actor_ref=1, request_uuid=req, now=NOW), consent)
        catalog = CatalogVoice("catalog-1", "license-ref-1", True)
        self.assertIs(check_voice(catalog, actor_ref=1, request_uuid=req, now=NOW), catalog)
        denied = [
            replace(consent, grantee_actor_ref=2), replace(consent, revoked_at=NOW),
            replace(consent, purposes=frozenset({Purpose.ANALYZE})),
            replace(consent, request_scope=uuid4()), replace(consent, valid_until=NOW),
            replace(catalog, license_verified=False), replace(catalog, license_verified=1),
            None, "voice-a",
        ]
        for voice in denied:
            with self.subTest(voice=voice), self.assertRaises(RightsDenied):
                check_voice(voice, actor_ref=1, request_uuid=req, now=NOW)


class Fin12Tests(SimpleTestCase):
    HAPPY = [fin.E.RIGHTS_PASSED, fin.E.RESOLVED, fin.E.TARIFF_PINNED, fin.E.QUOTED, fin.E.RESERVED,
             fin.E.ENQUEUED, fin.E.CLAIMED, fin.E.INTENT_RECORDED, fin.E.DISPATCH_ACK, fin.E.RESULT,
             fin.E.RESULT_VALID, fin.E.SETTLE_OK, fin.E.PUBLISH]

    def test_happy_path_reserves_before_dispatch(self):
        self.assertIs(fin.replay(self.HAPPY), fin.S.PUBLISHED_PRIVATE)
        self.assertLess(self.HAPPY.index(fin.E.RESERVED), self.HAPPY.index(fin.E.INTENT_RECORDED))
        with self.assertRaises(TransitionDenied):
            fin.replay([fin.E.RIGHTS_PASSED, fin.E.RESOLVED, fin.E.TARIFF_PINNED, fin.E.QUOTED,
                        fin.E.INTENT_RECORDED])

    def test_uncertain_never_releases_or_redispatches(self):
        uncertain = fin.replay(self.HAPPY[:8] + [fin.E.CONNECTION_LOST])
        self.assertIs(uncertain, fin.S.UNCERTAIN)
        for event in (fin.E.RELEASE, fin.E.DISPATCH_ACK, fin.E.INTENT_RECORDED, fin.E.CANCEL,
                      fin.E.FAIL, fin.E.SETTLE_OK, fin.E.PUBLISH, fin.E.RESULT):
            with self.subTest(event=event), self.assertRaises(TransitionDenied):
                fin.transition(uncertain, event, reservation_held=True)
        self.assertIs(fin.transition(uncertain, fin.E.SIGNED_NOT_EXECUTED), fin.S.RELEASED)
        self.assertIs(fin.transition(uncertain, fin.E.RECOVERY_GRANT), fin.S.RECOVERY_REQUIRED)

    def test_quarantined_result_is_never_published(self):
        q = fin.replay(self.HAPPY[:10] + [fin.E.RESULT_INVALID, fin.E.SETTLE_OK])
        self.assertIs(q, fin.S.SETTLED_WITHHELD)
        with self.assertRaises(TransitionDenied):
            fin.transition(q, fin.E.PUBLISH)

    def test_pre_dispatch_release_needs_held_reservation(self):
        failed = fin.replay([fin.E.RIGHTS_PASSED, fin.E.FAIL])
        with self.assertRaises(TransitionDenied):
            fin.transition(failed, fin.E.RELEASE)
        self.assertIs(fin.transition(failed, fin.E.RELEASE, reservation_held=True), fin.S.RELEASED)
        with self.assertRaises(TransitionDenied):
            fin.transition(fin.S.DISPATCH_INTENT, fin.E.CANCEL)
        with self.assertRaises(TransitionDenied):
            fin.transition("validated", fin.E.FAIL)

    def test_over_reserve_needs_reconciliation(self):
        s = fin.replay(self.HAPPY[:11] + [fin.E.SETTLE_OVER_RESERVE])
        self.assertIs(s, fin.S.RECONCILIATION_REQUIRED)
        with self.assertRaises(TransitionDenied):
            fin.transition(s, fin.E.PUBLISH)

    def test_terminal_states_accept_nothing(self):
        for state in fin.TERMINAL:
            for event in fin.E:
                with self.subTest(state=state, event=event), self.assertRaises(TransitionDenied):
                    fin.transition(state, event, reservation_held=True)


class ContractCatalogTests(SimpleTestCase):
    def test_v1_operations_all_covered_and_production_catalog_untouched(self):
        self.assertEqual(set(CONTRACTS), set(OPERATIONS))
        self.assertNotIn(PROVIDER_V2, {p.provider_id for p in CATALOG.providers()})
        for op, contract in CONTRACTS.items():
            with self.subTest(op=op):
                self.assertIs(contract.execution_class, ExecutionClass.LOCAL_SYNTHETIC)
                (provider, model), = contract.allowed_models
                self.assertNotEqual(model, op)
                spec = REGISTRY_V2.model(provider, model)
                self.assertIn(contract.capability, spec.capabilities)
                self.assertTrue(contract.input_modalities <= spec.input_modalities)
                self.assertEqual(synthetic_tariff(op).units, contract.pricing_units)
        self.assertFalse(any(p.paid for p in REGISTRY_V2.providers()))

    def test_model_serves_several_operations(self):
        models = {}
        for contract in CONTRACTS.values():
            (_, model), = contract.allowed_models
            models.setdefault(model, set()).add(contract.operation)
        self.assertEqual(models["mm-vision-1"], {"image_analyze", "live_vision"})
        self.assertEqual(models["mm-dsp-1"], {"mix", "master"})

    def test_external_always_denied(self):
        base = CONTRACTS["chat"]
        for cls in (ExecutionClass.EXTERNAL, ExecutionClass.LOCAL_PROCESSING):
            with self.subTest(cls=cls), self.assertRaises(ExternalDispatchDenied):
                assert_dispatch_allowed(replace(base, execution_class=cls))
        self.assertTrue(issubclass(ExternalDispatchDenied, RegistryError))

    def test_invalid_contracts(self):
        base = CONTRACTS["image_analyze"]
        slot = base.inputs[0]
        bad = [
            {"inputs": (replace(slot, min_count=2, max_count=1),)},
            {"inputs": (replace(slot, max_count=0, min_count=0),)},
            {"inputs": (slot, slot)},
            {"inputs": (replace(slot, max_count=9),)},
            {"inputs": (replace(slot, role="bad role"),)},
            {"inputs": (), "instruction": InstructionPolicy(InstructionMode.OPTIONAL)},
            {"outputs": ()}, {"pricing_units": frozenset()}, {"allowed_models": frozenset()},
            {"capability": "image_analysis"}, {"execution_class": "external"},
            {"contract_version": 0}, {"rights_purpose": "analyze"},
            {"inputs": (InputSlot("source", "image", 1, 1),)},
            {"outputs": (OutputSlot("result", "text"),)},
        ]
        for change in bad:
            with self.subTest(change=change), self.assertRaises(ContractViolation):
                replace(base, **change)
        self.assertIsInstance(base, CapabilityContract)
        self.assertEqual(Capability.IMAGE_ANALYSIS, base.capability)
        self.assertEqual(base.input_modalities, frozenset({Modality.IMAGE, Modality.TEXT}))
