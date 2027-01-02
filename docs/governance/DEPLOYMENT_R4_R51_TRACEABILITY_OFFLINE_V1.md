# Rückverfolgbarkeitsmatrix R4 / R5.1 (offline, synthetisch) — V1

Status: SYNTHETISCH. Keine Operational-Qualifikation. Kein Gesamtprozentwert.

Quellen:
- R4: `docs/deployment/DEPLOYMENT_GOVERNANCE_R4.md` (30 Fälle, DGR-T01 bis DGR-T30)
- R5.1: `docs/governance/DEPLOYMENT_AUTHORITY_R5_ACCEPTANCE_V1.md` (35 Gruppen: R4-T01 bis R4-T20, R5-T21 bis R5-T35)

Verdikte werden getrennt angegeben:
- `BEHAVIOR_VERDICT` = PASS / FAIL / BLOCKED / NOT_EXECUTED
- `CONTROL_QUALIFICATION` = VERIFIED_FOR_EXACT_SCOPE / NOT_QUALIFIED / NOT_VERIFIED

Regel: PASS nur, wenn das gesamte erwartete Ergebnis durch einen benannten Test belegt ist.
Teilabdeckung ergibt NOT_EXECUTED mit benannter Lücke. Provider-abhängige Fälle werden nicht
als ausgeführt behauptet.

## R4 — DGR-T01 bis DGR-T30

| ID | Erwartet | Synthetische Abdeckung (Testname) | Lücke | BEHAVIOR | CONTROL |
|---|---|---|---|---|---|
| DGR-T01 | ALLOW | test_successful_dispatch_is_checkpointed; grant_schema: test_valid_direct_active_is_admissible | realer Provider | PASS | NOT_QUALIFIED |
| DGR-T02 | DENY | test_signature_tamper; test_wrong_key; grant_schema: test_wrong_signing_key_rejected | — | PASS | NOT_QUALIFIED |
| DGR-T03 | DENY | test_signature_tamper (SHA-Änderung); test_gate_for_other_scope_denied | — | PASS | NOT_QUALIFIED |
| DGR-T04 | DENY | test_unknown_environment_denied | — | PASS | NOT_QUALIFIED |
| DGR-T05 | DENY | test_service_of_other_environment_denied | — | PASS | NOT_QUALIFIED |
| DGR-T06 | DENY | test_wrong_owner_denied | — | PASS | NOT_QUALIFIED |
| DGR-T07 | DENY | test_expiry; test_expired_rejected | — | PASS | NOT_QUALIFIED |
| DGR-T08 | DENY | test_revocation_persisted | — | PASS | NOT_QUALIFIED |
| DGR-T09 | DENY | test_reopen_replay | — | PASS | NOT_QUALIFIED |
| DGR-T10 | höchstens eine Übermittlung | test_concurrent (32 Threads, ein Gewinner) | nur lokale SQLite | PASS | NOT_QUALIFIED |
| DGR-T11 | STOP | nicht modelliert (kein GitHub-Adapter) | Adapter fehlt | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T12 | STOP | FakeProvider-Ausfall vor Übermittlung nicht getestet | Fall fehlt | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T13 | INDETERMINATE | test_timeout (Ergebnis UNKNOWN) | — | PASS | NOT_QUALIFIED |
| DGR-T14 | FAIL_CLOSED | keine Simulation fehlerhafter Antworten | Fall fehlt | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T15 | BLOCKED | test_receipt_mismatch; test_mismatch (In-Memory): Ausgabe BLOCKED, Zustand unverändert, nie VERIFIED | — | PASS | NOT_QUALIFIED |
| DGR-T16 | BLOCKED | test_missing_receipt_blocks_and_preserves_uncertainty; test_missing_observation (In-Memory): Ausgabe BLOCKED, Zustand unverändert, keine erneute Übermittlung | — | PASS | NOT_QUALIFIED |
| DGR-T17 | DENY | test_missing_observation (In-Memory); test_unwitnessed_state_not_verified_by_evidence | — | PASS | NOT_QUALIFIED |
| DGR-T18 | FAILED | FAILED_CONFIRMED wird vom Modell nicht erzeugt | Zustand fehlt | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T19 | keine doppelte Übermittlung | test_crash_* (17 Grenzen); test_crash_during_recovery | — | PASS | NOT_QUALIFIED |
| DGR-T20 | STOP | Speicherfehler-Injektion nicht getestet | Fall fehlt | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T21 | DENY | test_staging_grant_for_production_denied | — | PASS | NOT_QUALIFIED |
| DGR-T22 | ALERT | außerhalb des Offline-Scopes | externer Monitor | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T23 | ALERT | außerhalb des Offline-Scopes | externer Monitor | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T24 | DRIFT OPEN | Dokumentationsdrift-Prüfung nicht gebaut | Prüfung fehlt | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T25 | DENY | terminaler Zustand nur indirekt durch Zustandsprüfung | expliziter Test fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| DGR-T26 | DENY | kein Rollback-Pfad im Modell | Pfad nicht vorhanden | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T27 | DENY | test_receipt_mismatch (VERIFIED wird nicht gesetzt) | — | PASS | NOT_QUALIFIED |
| DGR-T28 | READ_ONLY_RECONCILIATION | test_marker_crash (BLOCKED, keine Übermittlung) | — | PASS | NOT_QUALIFIED |
| DGR-T29 | STOP | Main-Mitgliedschaft nicht modelliert | Modell fehlt | NOT_EXECUTED | NOT_VERIFIED |
| DGR-T30 | STOP / INDETERMINATE | test_revocation_between_marker_and_egress_suppresses_send | — | PASS | NOT_QUALIFIED |

## R5.1 — 35 Gruppen

Alle R5.1-Gruppen sind Operational- oder Fixture-Tests. Keine ist vollständig synthetisch
ausführbar. Deshalb wird keine Gruppe als PASS geführt.

| ID | Synthetische Teilabdeckung | Lücke | BEHAVIOR | CONTROL |
|---|---|---|---|---|
| R4-T01 | Grant-Schema: Signatur, Domäne, Kanonik, Duplikat, Schlüssel, CONDITIONAL nicht admissible | Activation-Record und Owner-Signatur fehlen | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T02 | Grant-Schema: Ablauf, Zukunft, TTL | Activation- und Release-Records fehlen | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T03 | Scope-Abweichung für SHA | Production-Staging-Attestation fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T04 | test_reopen_replay; test_ack_from_one_invocation_cannot_authorize_another | Gateway-Modell fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T05 | test_concurrent | Mehrfach-Slot-Prüfung fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T06 | test_revocation_persisted | Kommentar-Tombstone-Logik fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T07 | test_marker_crash; test_crash_* | auditierte Disposition fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T08 | test_timeout | reales Endpunkt-Testziel fehlt | NOT_EXECUTED | NOT_VERIFIED |
| R4-T09 | Receipt-Abgleich | Release-Entscheidung fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T10 | — | Paginierung nicht gebaut | NOT_EXECUTED | NOT_VERIFIED |
| R4-T11 | — | CI-Adapter fehlt | NOT_EXECUTED | NOT_VERIFIED |
| R4-T12 | — | Health- und Lease-Modell fehlt | NOT_EXECUTED | NOT_VERIFIED |
| R4-T13 | — | Dashboard-Rollen extern | NOT_EXECUTED | NOT_VERIFIED |
| R4-T14 | — | Provider-Credential-Scope extern | NOT_EXECUTED | NOT_VERIFIED |
| R4-T15 | — | Hook-Revocation extern | NOT_EXECUTED | NOT_VERIFIED |
| R4-T16 | — | Pfad-Inventar extern | NOT_EXECUTED | NOT_VERIFIED |
| R4-T17 | test_simultaneous_journal_witness_rollback_detected; test_witness_only_rollback_detected; test_journal_only_rollback_detected_by_snapshot | „kein automatisches Replay“ nicht belegt | NOT_EXECUTED | NOT_QUALIFIED |
| R4-T18 | test_revocation_between_marker_and_egress_suppresses_send | Latenzmessung fehlt | NOT_EXECUTED | NOT_VERIFIED |
| R4-T19 | — | Monitor-Ausfall nicht modelliert | NOT_EXECUTED | NOT_VERIFIED |
| R4-T20 | Gate-Prüfung (test_forged_gate_signed_by_grant_key_denied) | HOLD-Flags nicht im Modell | NOT_EXECUTED | NOT_QUALIFIED |
| R5-T21 | — | Generation-Fencing am realen Grenzpunkt fehlt | NOT_EXECUTED | NOT_VERIFIED |
| R5-T22 | — | Partition und Split-Brain nicht modelliert | NOT_EXECUTED | NOT_VERIFIED |
| R5-T23 | test_crash_* (Reservierung, Checkpoint, Marker, Ack, Antwort); test_ack_from_one_invocation_cannot_authorize_another | Ack-Verlust vor Versand und Audit fehlen | NOT_EXECUTED | NOT_QUALIFIED |
| R5-T24 | test_crash_dispatch_post_accept; test_crash_dispatch_post_final_write | GitHub-Publikation fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| R5-T25 | — | Transport-Retry und Redirect nicht modelliert | NOT_EXECUTED | NOT_VERIFIED |
| R5-T26 | key_epoch-Prüfung (grant_schema) | Schlüsselrotation und Registry-Ausfall fehlen | NOT_EXECUTED | NOT_QUALIFIED |
| R5-T27 | — | Policy-Epoch-Replay nicht explizit getestet | NOT_EXECUTED | NOT_QUALIFIED |
| R5-T28 | test_simultaneous_journal_witness_rollback_detected; test_anchor_digest_mismatch_detected_by_client | Wiederherstellung und reine Reservierungs-Beweise fehlen | NOT_EXECUTED | NOT_QUALIFIED |
| R5-T29 | test_stale_gate_after_revocation_denied; test_revocation_between_marker_and_egress_suppresses_send | Policy-Änderung zwischen Schritten fehlt | NOT_EXECUTED | NOT_QUALIFIED |
| R5-T30 | test_revocation_between_marker_and_egress_suppresses_send | Latenzmessung fehlt | NOT_EXECUTED | NOT_VERIFIED |
| R5-T31 | — | geschützte Ressourcen extern | NOT_EXECUTED | NOT_VERIFIED |
| R5-T32 | — | direkte Pfade extern | NOT_EXECUTED | NOT_VERIFIED |
| R5-T33 | — | vertrauenswürdige Uhr nicht implementiert | NOT_EXECUTED | NOT_VERIFIED |
| R5-T34 | REDEPLOY ohne Policy abgelehnt (grant_schema); test_reopen_replay | Policy-Epoch und Altgrant-Replay extern | NOT_EXECUTED | NOT_QUALIFIED |
| R5-T35 | Ack-Ablehnung (test_deployment_witness_ack_offline) | Witness-Ausfall und Wiederherstellung fehlen | NOT_EXECUTED | NOT_QUALIFIED |

## Unabhängige Befunde A01 bis A05

Quelle: Quelltextprüfung von PR #963, nachgestellt auf `23efa9bf`. Tests: `config/test_deployment_findings_offline.py`.

| Befund | Umsetzung | Testklasse | Stand | Bleibt offen |
|---|---|---|---|---|
| A01 Witness nicht registriert | Signiertes Register; der Schlüssel des Registers ist im Journal hinterlegt | `A01Enrollment` | synthetisch behoben | W-02 bleibt NOT_QUALIFIED; ein Rollback von Journal und Register zusammen ist lokal nicht erkennbar |
| A02 Unterschrift über ungeprüften Text | Witness liest das Journal selbst und prüft Übergang und Beleg | `A02Attestation` | synthetisch behoben | Provider-Objekt kommt weiter vom Ausführer |
| A03 Lücke zum Anchor | eine Regel für Lesen, Checkpoint, Versand, Abstimmung und Wiederherstellung | `A03Recovery` | synthetisch behoben | gemeinsamer Rollback aller lokalen Dateien |
| A04 Widerruf nach letzter Prüfung | keine; nur Grenzen und Testentwurf in `DEPLOYMENT_A04_EGRESS_BOUNDARY_OFFLINE_V1.md` | `A04EgressBoundary` (erwarteter Fehler) | **OPEN** | Abweisung an der Schreibgrenze |
| A05 Typen im Gate | exakte Typen und Grenzen vor jeder Entscheidung | `A05GateTypes` | synthetisch behoben | Zeitwerte kommen weiter vom Aufrufer |

„Synthetisch behoben“ ist keine Betriebsqualifikation.

## Zusammenfassung

- R4: die Verdikte sind getrennt angegeben. Nicht jeder PASS-Eintrag ist eine Betriebsqualifikation.
- R5.1: keine Gruppe hat PASS. Das ist eine ehrliche Feststellung. Die Gruppen erfordern echte Fixtures, Provider, Gateway, Uhr oder Messungen.
- Keine Gesamtprozentwerte. Keine Gesamt-PASS-Aussage.
- Alle Verdikte gelten nur für den synthetischen Offline-Scope.
