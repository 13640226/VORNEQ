# PR #943 — ADR-Vorlage: fünf offene Entscheidungen

Datum: 2026-12-30. **DESIGN_DIRECTION_ACCEPTED_BY_OWNER (2026-12-30, 07:27 Europe/Berlin, im Chat mit dem Kandidatenautor).** Der Eigentümer hat die fünf Empfehlungen als Entwurfsrichtung bestätigt. Das ist keine Freigabe für Dienst, Provider, Kosten, Schlüssel, Datenbank, Migration, LAB, Push, Merge oder Deploy und schließt keinen Befund.

## 1. Generation-Fence und Lease-Fence

| Option | Vorteil | Risiko |
|---|---|---|
| A. Getrennt (heutiger Stand) | Frühere Checkpoints bleiben unverändert prüfbar | Zwei Zahlen, Verwechslungsgefahr |
| B. Vereinheitlicht | Ein Begriff wie in V2.2 | Jede Lease änderte den StreamKey und damit die Checkpoint-Kette |

**Empfehlung A**, mit klar getrennten Namen im Vertrag und der Regel: Lease-Fence > Generation-Fence, beide nie wiederverwendet.

## 2. Reichweite des Witness

| Option | Vorteil | Risiko |
|---|---|---|
| A. Ein Witness je Speicher | Erkennt jeden Verlust, auch fehlende Streams | Alle Schreibvorgänge nacheinander |
| B. Je Autorisierung | Mehr Parallelität | Ein komplett verschwundener Stream fällt nicht auf |
| C. Je Ziel (Repo, PR, Head) | Mittelweg | Verschwundene Ziele fallen nicht auf; mehr Zustände |

**Empfehlung A.** Merge-Freigaben sind selten; Vollständigkeit wiegt mehr als Durchsatz.

## 3. Betreiber und Ausfalldomäne

| Option | Vorteil | Risiko |
|---|---|---|
| A. Eigener Dienst bei anderem Provider | Klarste technische Trennung | Betrieb, Kosten, weitere Schlüssel |
| B. Gemeinsam mit dem Anchor | Weniger Betrieb | Ein Ausfall oder Angriff trifft beide Nachweise |
| C. Tabelle in derselben Datenbank | Einfach | Restore setzt beide zurück; **ungeeignet** |

**Empfehlung A**, ersatzweise B mit getrennten Schlüsseln und ausdrücklich angenommenem Restrisiko. C ausschließen.

## 4. Verwaister Intent

| Option | Vorteil | Risiko |
|---|---|---|
| A. Dauerhaft gesperrt (heutiger Stand) | Sicherster Zustand | Autorisierung unbrauchbar, ohne belegten Abschluss |
| B. Belegter Abschluss durch den Eigentümer | Nachvollziehbares Ende | Neue privilegierte Operation |
| C. Automatisch nach Frist | Bequem | Verstößt gegen V2.2; **ungeeignet** |

**Empfehlung B**, zunächst nur als Entwurf: höherer Fence, bezeugter Speicher, unveränderter Tip, kein CONSUME-Ereignis, an den exakten Intent gebundene signierte Eigentümerentscheidung. Ergebnis ist ein eigener Endzustand der Autorisierung, nie wieder ACTIVE. `prove_and_abort_uncommitted_intent` wird dafür nicht verwendet.

## 5. Lebenszyklus und neue Generation

Der Speicher erlaubt einen Nachfolger nur nach REVOKED, RECOVERY_CLOSED oder MERGE_FAILED (letzteres seit dem Ergebnis-Kandidaten V1).

| Übergang | Vorschlag | Voraussetzung |
|---|---|---|
| ACTIVE → EXPIRED | eigenes Ereignis, kein stiller Zeitvergleich | vertrauenswürdige Zeit (RR-15) |
| ACTIVE → SUPERSEDED | atomar mit Generation + 1 in einer Transaktion | Transaktion über zwei Streams, beide Leases, beide Anchor-Belege |
| CONSUMED → MERGED | nur nach unabhängiger Beobachtung von exaktem PR und Head | Observer |
| CONSUMED → MERGE_FAILED | nur bei endgültigem Fehlschlag; unklar → QUARANTINED | Observer |
| Neue Generation | nach REVOKED, EXPIRED, SUPERSEDED, MERGE_FAILED, RECOVERY_CLOSED | nie aus ACTIVE, CONSUMED, QUARANTINED; nach MERGED ausgeschlossen |

**Empfohlene Reihenfolge:** MERGED/MERGE_FAILED als reines Modell, dann SUPERSEDED, zuletzt EXPIRED.

## Entscheidungsfeld

| Nr. | Empfehlung | Entscheidung des Eigentümers |
|---|---|---|
| 1 | A | bestätigt (Entwurfsrichtung) |
| 2 | A | bestätigt (Entwurfsrichtung) |
| 3 | A | bestätigt (Entwurfsrichtung); Provider und Kosten offen |
| 4 | B (nur Entwurf) | bestätigt, nicht implementiert |
| 5 | Reihenfolge wie oben | bestätigt; MERGED/MERGE_FAILED als Kandidat vorhanden |

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `PHASE_1=FAIL`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
