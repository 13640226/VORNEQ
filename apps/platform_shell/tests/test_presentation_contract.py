"""V11.1F-B1: Capability Presentation contract — invariants I1–I7 and negative controls."""
from dataclasses import FrozenInstanceError, fields

from django.test import SimpleTestCase

from apps.platform_shell.presentation.contract import (
    PRESENTATION_CONTRACT_VERSION, Admission, Availability, CapabilityPresentation, ContractViolation, Readiness,
    Reason)
from apps.platform_shell.registry import PLATFORM_CONTRACT_VERSION, AppManifest


def entry(**overrides):
    values = dict(presentation_id="ui.test.entry", app_slug=None, title="T", category="test",
                  readiness=Readiness.RELEASED, admission=Admission.ENTRY_OFFERED, reason=Reason.NONE,
                  destination="/en/test/", read_only_destination=None, authenticated=True, public=False)
    values.update(overrides)
    return CapabilityPresentation(**values)


class PresentationInvariantTests(SimpleTestCase):
    def test_valid_entries(self):
        entry()
        entry(admission=Admission.READ_ONLY, reason=Reason.HISTORY_ONLY, destination=None,
              read_only_destination="/en/history/")
        entry(admission=Admission.DENIED, reason=Reason.NOT_PERMITTED, destination=None)
        entry(admission=Admission.UNKNOWN, reason=Reason.PREDICATE_ERROR, destination=None)
        entry(authenticated=False, public=True)

    def test_immutable(self):
        e = entry()
        with self.assertRaises(FrozenInstanceError):
            e.admission = Admission.DENIED

    def test_i1_non_operational_readiness_never_offers_or_links(self):
        for readiness in (Readiness.PLANNED, Readiness.FOUNDATION, Readiness.LAB_ONLY, Readiness.SUSPENDED,
                          Readiness.DEPRECATED):
            with self.subTest(readiness=readiness):
                with self.assertRaises(ContractViolation):
                    entry(readiness=readiness)
                with self.assertRaises(ContractViolation):
                    entry(readiness=readiness, admission=Admission.DENIED, reason=Reason.NOT_RELEASED)
                with self.assertRaises(ContractViolation):
                    entry(readiness=readiness, admission=Admission.READ_ONLY, reason=Reason.HISTORY_ONLY,
                          destination=None, read_only_destination="/en/x/")
                entry(readiness=readiness, admission=Admission.DENIED, reason=Reason.NOT_RELEASED, destination=None)

    def test_i2_entry_offered_needs_destination(self):
        with self.assertRaises(ContractViolation):
            entry(destination=None)

    def test_entry_offered_cannot_carry_second_destination(self):
        with self.assertRaises(ContractViolation):
            entry(read_only_destination="/en/history/")

    def test_i3_read_only_exposes_only_read_only_destination(self):
        with self.assertRaises(ContractViolation):
            entry(admission=Admission.READ_ONLY, reason=Reason.HISTORY_ONLY, read_only_destination="/en/h/")
        with self.assertRaises(ContractViolation):
            entry(admission=Admission.READ_ONLY, reason=Reason.HISTORY_ONLY, destination=None)

    def test_i4_i5_denied_and_unknown_carry_no_destination(self):
        for admission in (Admission.DENIED, Admission.UNKNOWN):
            with self.subTest(admission=admission), self.assertRaises(ContractViolation):
                entry(admission=admission, reason=Reason.NOT_PERMITTED)
            with self.subTest(admission=admission, ro=True), self.assertRaises(ContractViolation):
                entry(admission=admission, reason=Reason.NOT_PERMITTED, destination=None,
                      read_only_destination="/en/h/")

    def test_i6_guests_only_get_public_entries(self):
        with self.assertRaises(ContractViolation):
            entry(authenticated=False, public=False)
        with self.assertRaises(ContractViolation):
            entry(authenticated=False, public=False, admission=Admission.READ_ONLY, reason=Reason.HISTORY_ONLY,
                  destination=None, read_only_destination="/en/h/")
        entry(authenticated=False, public=False, admission=Admission.DENIED, reason=Reason.AUTH_REQUIRED,
              destination=None)

    def test_reason_consistency_negative_controls(self):
        with self.assertRaises(ContractViolation):
            entry(reason=Reason.NOT_PERMITTED)
        with self.assertRaises(ContractViolation):
            entry(admission=Admission.DENIED, destination=None)  # DENIED without reason

    def test_namespace_types_and_destinations(self):
        for bad in ("ai.chat", "ui.", " ui.x", "read_artifact_v1", 7, None):
            with self.subTest(pid=bad), self.assertRaises(ContractViolation):
                entry(presentation_id=bad)
        for url in ("https://evil.example/", "//evil.example/", "javascript:alert(1)", "relative/path"):
            with self.subTest(url=url), self.assertRaises(ContractViolation):
                entry(destination=url)
        with self.assertRaises(ContractViolation):
            entry(admission="ENTRY_OFFERED")
        with self.assertRaises(ContractViolation):
            entry(authenticated=1)
        with self.assertRaises(ContractViolation):
            entry(app_slug="")
        with self.assertRaises(ContractViolation):
            entry(contract_version=2)

    def test_availability_negative_controls(self):
        Availability(Admission.DENIED, Reason.AUTH_REQUIRED)
        with self.assertRaises(ContractViolation):
            Availability("DENIED")
        with self.assertRaises(ContractViolation):
            Availability(Admission.ENTRY_OFFERED, destination_name="")
        with self.assertRaises(ContractViolation):
            Availability(Admission.ENTRY_OFFERED, destination_name=" ai_core:chat")


class ContractVersionTests(SimpleTestCase):
    """The presentation contract is versioned on its own; AppManifest v1 is untouched."""

    def test_versions_are_independent(self):
        self.assertEqual(PRESENTATION_CONTRACT_VERSION, 1)
        self.assertEqual(PLATFORM_CONTRACT_VERSION, 1)

    def test_app_manifest_fields_are_unchanged(self):
        self.assertEqual([f.name for f in fields(AppManifest)], [
            "slug", "label", "url_name", "order", "show_in_primary_nav", "requires_authentication",
            "active_namespaces", "urlconf", "route_prefix", "capabilities", "contract_version"])
