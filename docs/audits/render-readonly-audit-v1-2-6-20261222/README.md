# Render-Read-only-Audit V1.2.6

**Datum:** 2026-12-22 · **Status:** lokal geprüft, keine unabhängige Prüfung

Das Skript prüft lesend über die Render-API, ob `VORNEQ_RELEASE` direkt an den beiden Diensten oder in verknüpften Environment Groups gesetzt ist. Es sendet nur `GET` an vier fest erlaubte Pfade. Es ändert nichts und startet kein Deployment.

| Datei | Bytes | SHA-256 |
|---|---|---|
| `vorneq_render_readonly_audit_v1_2_6.ps1` | 14587 | `77e8b5ebe38daf3e552d59a8e9d42531929f40c058881c11be8f25ad5bd7c03f` |
| `vorneq_render_v1_2_6_mock_regression_tests.ps1` | 30780 | `b233ec81757d5d1686f209bdd241debd5979e2b71bf59849ebb8ed25c8ddfda2` |

## Verwendung

```powershell
# Tests, nur gegen 127.0.0.1, etwa zwei Minuten
powershell -NoProfile -ExecutionPolicy Bypass -File .\vorneq_render_v1_2_6_mock_regression_tests.ps1

# Echter Lauf: nur durch den Eigentümer. Der API-Key wird verdeckt eingegeben.
powershell -NoProfile -ExecutionPolicy Bypass -File .\vorneq_render_readonly_audit_v1_2_6.ps1
```

| Exit-Code | Bedeutung |
|---|---|
| 0 | `COMPLETE`: alle Pflichtnachweise sind `VERIFIED` |
| 1 | `FAILED` oder `ABORTED` |
| 2 | `INCOMPLETE`: mindestens ein Nachweis ist `UNKNOWN`, `BLOCKED` oder `NOT_TESTED` |

Ein 404 beweist nicht, dass die Variable fehlt. Er ergibt `UNKNOWN_404` und damit `INCOMPLETE`.

## Änderungen seit V1.2.5

1. Nach Strg+C ist der Exit-Code 1 statt 0 (V125-REV-02).
2. Abgeschnittene Antworten werden abgelehnt. PowerShell 5.1 hatte sie stillschweigend angenommen.
3. Die Normalisierung des Werts (`strip().lower()` wie in `config/health.py`) ist beschrieben und getestet (V125-REV-01).

## Testergebnis

| Umgebung | Bestanden | Fehlgeschlagen | Mock-Anfragen |
|---|---|---|---|
| Windows PowerShell 5.1.26100.10248 | 127 | 0 | 534 |
| PowerShell 7.4.6, Linux | 127 | 0 | 534 |

## Grenzen

- Skript und Tests stammen vom selben Autor (Claude). Eine unabhängige Prüfung durch einen Menschen fehlt.
- Die Tests verwenden einen lokalen Mock-Server. Sie belegen kein Verhalten der echten Render-API.
- Die CI dieses Repositorys führt diese PowerShell-Tests nicht aus.
- Strg+C wirkt während einer wartenden Anfrage erst nach bis zu 30 Sekunden.
- Schutz vor Windows-Systemprotokollen, Speicherabbildern oder anderer Software auf dem Rechner ist nicht zugesichert.

Diese Dateien erteilen keine Freigabe für Deployment, Migration oder Release. `RELEASE_GATE = NO_GO` bleibt bestehen.

## Sitzungszustand

- Das Skript stellt am Ende die Fehlereintraege des Aufrufers wieder her und entfernt nur die eigenen (Test G7b).
- `Set-PSDebug -Off` ist noetig, damit Tracing den Schluessel nicht ausgibt. Der vorherige Zustand ist nicht auslesbar. Deshalb das Skript nur als eigenen Prozess starten (`powershell -NoProfile -File ...`), nie mit `&` oder Dot-Sourcing in einer bestehenden Sitzung.
- Die Ergebnistabelle oben (127 Tests) stammt vom Autor vor dieser Korrektur; nach der Korrektur gibt es 128 Tests.
