# ADR-021 — Product-First Release Governance

Status: Vorgeschlagen (Owner-Entscheidung erforderlich)
Datum: 2026-12-07
Owner: Hamid Reza Asadian Dehaghani

## Kontext
- VORNEQ ist ein Ein-Personen-Projekt. Ein unabhängiger menschlicher Reviewer ist nicht verfügbar.
- Im Repository wurde **keine** rechtliche, vertragliche oder zertifizierungsbedingte Quelle für eine allgemeine Pflicht zum externen Review gefunden. Die Pflicht entstand als interne Projektpolitik (AACEF, Gate D/Q/E).
- Fehlender Nachweis im Repository beweist nicht, dass keine externe Pflicht existiert. Diese Prüfung bleibt beim Owner (siehe „Offene Prüfung").
- Die Chat-Freigabe war an einen SHA-Pin gebunden. Jeder gültige Deploy sperrte Chat erneut (`LEGACY_SHA_MISMATCH`).

## Entscheidung
1. **Interne Pflicht zum externen Review entfällt** für: UI, Dokumentation, Refactoring, Inventar, Manifest-Prüfung, Regression, Synthetic LAB, Mock-Provider, isolierte Recovery-Tests, Performance-Tests, Formal Discovery.
   Ersatz: grüne CI (Required Checks des Rulesets), automatisierte Tests, Selbst-Review im PR, Owner-Merge.
2. **Owner-Freigabe (eine gebündelte Entscheidung) bleibt Pflicht** für: Production-Deploy, Live-Migration, Änderung bezahlter Provider-Limits, Aktivierung kostenpflichtiger Calls, Änderungen an Secrets/ACL, Löschung von Nutzerdaten.
3. **Track D geparkt:** AACEF, D-Series, PQC, Historical Evidence, CR2G–CR5, Advanced Formal Qualification = `PARKED`. Nachweise bleiben erhalten. PARKED ist weder Sicherheitsfreigabe noch Risikoakzeptanz und blockiert keinen Release.
4. **Chat-Release-Kontrolle:** optionaler Modus `VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=true`. Der vom Owner deployte SHA des erwarteten Services gilt als Release. Service-ID, Umgebung und `DEBUG=False` werden weiter geprüft. Bezahlte Image-Freigabe bleibt unverändert.

## Begründung der Äquivalenz (Punkt 4)
Der SHA-Pin war ein Env-Wert, den dieselbe Person mit Render-Zugriff setzt, die auch deployt. Er fügte keine unabhängige Kontrolle hinzu. Die wirksamen Kontrollen sind:
- `main` geschützt (Ruleset 28308775, 13 Required Checks, 0 Bypass);
- Render Auto-Deploy aus;
- Deploy nur durch den Owner.

Restrisiko (unverändert gegenüber dem Pin): Wer Render-Dashboard-Zugriff hat, kann einen beliebigen Commit deployen. Gegenmaßnahmen: Render-Konto mit 2FA, keine weiteren Team-Mitglieder.

## Offene Prüfung (kein Schema-Projekt)
Owner bestätigt schriftlich (Issue-Kommentar), ob Verträge mit Kunden, Fördergebern oder Zertifizierungen einen externen Review verlangen. Wenn ja: nur der dort genannte Umfang bleibt review-pflichtig.

## Rechtliche Pflichten vor öffentlichem Launch (technische Einschätzung, keine Rechtsberatung)
- Impressum (§ 5 DDG)
- Datenschutzerklärung (Art. 13 DSGVO)
- AVV/DPA mit Render und OpenAI (Art. 28 DSGVO)
- KI-Transparenzhinweis für Chat (AI Act, Art. 50)
- Löschkonzept
- AGB bei zahlenden Nutzern
