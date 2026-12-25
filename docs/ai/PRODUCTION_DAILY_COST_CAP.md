# LED-01: Tagesgrenze für KI-Kosten in Production

Entscheidung des Eigentümers vom 25.12.2026: höchstens **1 USD pro Tag insgesamt** und **0,50 USD pro Tag und Nutzer**.

## Regeln
- Geprüft wird in `apps.ai_ledger.service.reserve_with_config()`, in derselben Transaktion wie die Reservierung und bei gesperrter Kontozeile. Gleichzeitige Anfragen können die Grenze nicht überschreiten.
- Jede Production-Reservierung wird geprüft. Kein Aufrufer kann die Grenze weglassen.
- Ein Tag beginnt um 00:00 Uhr UTC.
- Gezählt werden alle Production-Reservierungen des Tages auf dem Ledger-Konto: `finalized` mit dem beobachteten Betrag, `reserved` und `uncertain` mit dem vollen reservierten Betrag.
- Abgelehnt wird, wenn bereits gebundener Betrag plus Höchstbetrag der neuen Frage über der Grenze läge. Es entsteht keine Reservierung und kein Modellaufruf.
- Eine einzelne sehr lange Frage, deren Höchstbetrag über der Nutzergrenze liegt, wird ebenfalls abgelehnt.
- Antwort: `429 rate_limited` mit `reason = DAILY_LIMIT_REACHED`. Das Protokoll nennt nur `kind=total|user`, keine Nutzerdaten.
- Staging behält seine eigene Grenze (`STAGING_DAILY_COST_CAP.md`) und meldet jetzt denselben Grund.

## Werte ändern
| Variable | Bedeutung | Ohne Eintrag |
|---|---|---|
| `VORNEQ_AI_PRODUCTION_DAILY_CAP_MICROUSD` | alle Nutzer zusammen | `1000000` (1 USD) |
| `VORNEQ_AI_PRODUCTION_USER_DAILY_CAP_MICROUSD` | ein Nutzer | `500000` (0,50 USD) |

Angabe in Mikro-USD: `1000000` entspricht 1 USD. Erlaubt sind 1 bis 50000000. `0`, Kommazahlen und andere ungültige Werte stoppen neue Fragen (`LEDGER_UNAVAILABLE`), statt die Grenze aufzuheben.

## Grenzen dieses Schutzes
Der Betrag ist eine Schätzung der Anwendung. Das Ausgabenlimit im OpenAI-Projekt bleibt als unabhängiger Schutz nötig.
