# ADR-022 — Ledger pro Umgebung in der Anwendungsdatenbank (Architecture B)

Status: **Angenommen als Architekturziel** — Owner-Entscheidungen vom 2026-12-07.
Implementierungsstatus: **LAB / OPERATIONAL HOLD**, keine Freigabe zur
Migration, Aktivierung, bezahlten Verarbeitung oder zum Deployment.

Die [historische Fassung vor RECOVERY-28F](https://github.com/13640226/VORNEQ/blob/a591e7152740356dc27e40bafe8b2f7dbe203022/docs/adr/022-ledger-per-environment.md)
bleibt unverändert im Git-Verlauf erhalten. Ihre früheren Copy-, Rollback-,
Guard-Installation- und Live-Umzugsalgorithmen sind **superseded** und keine
Anleitung für den aktuellen Code. Keine Owner-Session-Variable ist ein
qualifizierter Sicherheits- oder Wartungs-Bypass.

## Owner-Entscheidungen (unverändert)

1. Architecture B: getrenntes Budget für Staging und Production.
2. Eigene DB-Rollen statt eines separaten produktiven PostgreSQL-Schemas,
   unter der Voraussetzung wirksam getrennter Eigentums- und Zugriffsrechte.
   Disposable LAB-Journale dürfen eigene, geschützte Schemas verwenden.
3. App-Rolle ist nicht Eigentümer der Ledger-Tabellen; kein DDL, DELETE,
   TRUNCATE. Finanzielle Zustandsübergänge müssen mechanisch beschränkt sein;
   ein DELETE-Verbot allein ist kein vollständiges Append-only.
4. AIChatRequestGuard / Idempotenz, UNCERTAIN, Provider-Reconciliation und
   Emergency Stop bleiben erhalten. Kein Retry eines bezahlten Dispatchs.
5. Keine neuen kostenpflichtigen Dienste oder Datenbanken. Ziel sind die
   bestehenden Staging- und Production-Datenbanken.
6. Production-Chat bleibt geschlossen, bis Bereitschaft und Freigabe
   separat nachgewiesen sind. Jede Live-Wirkung benötigt Owner-Freigabe.

## Aktueller Codepfad und belegte Reichweite

| Baustein | Status |
|---|---|
| Read-only Abgleich | PR #842 hat den Bericht und die isolierten ACL-LAB-Tests übernommen. `move_ready` ist Diagnose, keine Schreib- oder Release-Autorisierung. |
| Routing | `shared` bleibt Standard. `local` ist ein Development-LAB-Modus. Staging/Production mit `local` werden beim Settings-Import mit `HOLD_LOCAL_LEDGER_AUTHORITY_NOT_QUALIFIED` abgewiesen. Kein Rückfall auf shared bei ungültiger Konfiguration. |
| Chat-Bindung | Im lokalen LAB verbindet `reserve(..., on_reserved=...)` Reservierung und Job-Bindung in derselben Transaktion; shared verbietet den Hook. Der zuvor committed Idempotenz-Anker bleibt erhalten. Das ist keine unabhängige Finanzautorität. |
| Copy | Read-only Planung bleibt diagnostisch. Confirm verlangt stabile Transfer-UUID, lokale LAB-Konfiguration und eine explizite qualifizierte Authority. Default DENY. Der historische Schreibalgorithmus ist nur Test-Fixture. |
| Rollback | Planung und Confirm verlangen Authority; Default DENY. Originaltransfer, beide DB-Identitäten, exakte Historie, zusätzliche Kosten und Receipt müssen gebunden sein. Cutover-ID ist nur Audit-Label. |
| Guard-Installation | Der aktuelle Befehl verweigert immer die nicht qualifizierte Installation, auch Dry-Run und triggers-only. Kein Fallback auf die historische Fixture. |
| Rechte | 28E testet getrennte eingeschränkte Logins und NOLOGIN-Owner. Die Writer besitzen noch eng begrenzte direkte INSERT/UPDATE-Rechte; das ist keine DB-erzwungene One-Time Admission. |

## Durable Transfer und Rollback — enger LAB-Vertrag

RECOVERY-28C/28D/28E betreffen ausschließlich synthetische, eingefrorene
Konten mit FINALIZED Production-Textbuchungen, zwei Disposable DBs innerhalb
desselben PostgreSQL-Clusters und keine realen Provider-Aufrufe.
Source Intent und Allocation-Marker werden gemeinsam committed, Destination
Copy und internes Receipt gemeinsam, Source-Acknowledgement erst nach
Destination-Commit. Verlorenes ACK wird durch exakte Prüfung des Receipts und
des tatsächlichen Zielzustands behandelt; fehlende oder abweichende Evidenz
bedeutet HOLD. Rollback bucht ausschließlich zusätzlich belegte Textkosten,
einmalig; Buchung, consumed_before und Receipt sind atomar auf der Quelle.
Beide Konten bleiben eingefroren; Allocation bleibt bestehen. Kein
automatisches Reaktivieren, Routing-Wechsel, Refund oder Löschen.

Die LAB-Kontrollen prüfen Source-Cap, History/Policy, Marker und Conservation
unter Locks. Historie wird im Ziel genau einmal in finalized_micro gezählt.
Allocation ist kein Verbrauch. Für den künftigen Mehrumgebungs-Cap zählen
auch noch nicht übertragene FINALIZED-Kosten; keine Überbuchung, keine
mehrfachen Marker pro Umgebung, keine neue shared-Reservierung nach
Allocation. Die mechanische, adversarial qualifizierte Cap-Enforcement im
unabhängigen SQL-Admission-Pfad bleibt offen.

Keine Qualifikation für Image-, Provider-bound- oder externe Usage, mehrere
Konten/Umgebungen, Cross-Cluster-Cutover, physischen Trust-Domain-Ausfall,
privilegierten Host-Angriff oder verteilte Atomizität. Der Paid-Image-Worker
verwendet weiterhin den bisherigen shared Preflight; keine Aktivierung.

## Sicherheitsgrenze und nächste Schritte

Für eine qualifizierte Financial Authority sind NOLOGIN-Ownership,
vollständige effektive ACL, keine direkten Writer-Mutationsrechte,
operation- und state-bound SQL-Admission, Single-Use pro Mutation/Attempt,
authentisierte Grant/Receipt-Evidenz, unabhängige Commit-Beobachtung,
mechanische Cap-Kontrolle und Crash-/Replay-/Concurrency-Qualifikation
erforderlich. Die normale Reserve/Settle/Release-Lifecycle-Autorität und die
Cutover-Autorität sind unterschiedliche Verträge; keine pauschale Umleitung
bestehender Shared-Pfade.

Siehe [28C](../RECOVERY_28C_LAB.md),
[28C Integration](../RECOVERY_28C_INTEGRATION.md),
[28D](../RECOVERY_28D.md), [28E](../RECOVERY_28E.md) und
[28F-A](../RECOVERY_28F_A.md). Die historischen FIN11/FIN12-LABs
vertrauen dem authentisierten Issuer beziehungsweise der ACK-Bridge für die
Signaturprüfung; sie beweisen keine native Ed25519-Prüfung in PostgreSQL.

## Live-Umzug: gesperrt

Die frühere Schritt-für-Schritt-Anleitung ist superseded. Vor einem
Live-Umzug sind unabhängige Finanzautorität, tatsächliche Rollen/ACL,
DB-Identität, Backups/Restore, vollständige Reconciliation, Cap,
operationalisierte Recovery, genaue Release-SHA und separate Owner-Freigabe
nachzuweisen. Es gibt hier keine ausführbare Live-Anleitung.
Die bisherige gemeinsame Ledger-DB bleibt erhalten. Keine automatische
Aufhebung des Emergency Stop. Keine neue kostenpflichtige Infrastruktur.

**LIVE_RELEASE_HOLD = PRESERVED.**
