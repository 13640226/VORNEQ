# AI Gateway V2 — Quellprüfung und Entwurf

Stand: 2026-12-30, geprüft gegen `main` `5af944c0`; `apps/ai_ledger` ist seitdem unverändert. Nur Entwurf: kein Code, kein Provider, keine Kosten.

## 1. Was heute vorhanden ist

| Fähigkeit | Stand | Fundstelle |
|---|---|---|
| Provider- und Modellregister mit Fähigkeiten | vorhanden | `provider_registry.py`, ADR-0007 |
| Auflösung mit Umgebung, Notstopp, Akteur, Ledger-Pflicht | vorhanden | `provider_resolution.py` |
| Reservieren, Aufrufen, Abrechnen; unbekannter Ausgang zählt voll | vorhanden | `budgeted_provider.py`, `ai_ledger/service.py` |
| Tagesgrenzen Staging; Production gesamt und je Nutzer | vorhanden | `ai_ledger/service.py` |
| Streaming, Stopp, dauerhafte Aufträge, Wiederaufnahme | vorhanden, eigene Schalter | `streaming.py`, `chat_jobs.py`, `request_recovery.py` |
| Kontextplanung und Eingabegrenzen | vorhanden | `model_limits.py` |
| Verlauf, Suche, Archiv, Export, Rückmeldung, Markdown | vorhanden | `views_conversations.py`, `assets/js/phase-c-chat.js` |
| Zweiter Text-Provider | nur Offline-Codec für Claude, kein Netzwerk | `providers/claude_offline.py`, `claude_streaming.py` |
| Google, DeepSeek, lokale Modelle | fehlt | — |
| Schutzschalter bei Provider-Ausfall | fehlt | — |
| Ausweichen auf einen anderen Provider | fehlt, in V7-01 bewusst ausgeschlossen | ADR-0007 |
| Monatsgrenze | fehlt | — |
| Antwort neu erzeugen | fehlt | — |

Ein Modellname für Text steht nicht im Code; er kommt aus `VORNEQ_AI_PHASE_B_MODEL`.
Dieser Entwurf nennt deshalb keine neuen Modellnamen.

## 2. Entscheidung

Das vorhandene Register wird erweitert. Ein zweites Gateway daneben würde die
AST-Wächter und die Ledger-Pflicht umgehbar machen (ADR-0007, COR-01).

## 3. Bausteine

**G1 Monatsgrenze.** Wie die Tagesgrenze, in derselben gesperrten Transaktion:
Summe aller Reservierungen seit Monatsbeginn (UTC), offene und unklare zum vollen
Betrag. Kein neues Feld nötig, `created_at` genügt. Fehlt der Wert oder ist er
ungültig, wird abgelehnt. Betrifft Production gesamt, je Nutzer und Staging.

**G2 Schutzschalter.** Je Provider: geschlossen, offen, halb offen. Es zählen nur
Fehler des Providers, nicht abgelehnte Eingaben oder erreichte Grenzen. Offen heißt
Ablehnung vor der Reservierung. Halb offen lässt genau eine Anfrage zu. Fällt der
gemeinsame Speicher aus, gilt der Schalter als geschlossen: Er schützt die
Verfügbarkeit, die Kosten schützt weiter das Ledger.

**G3 Wiederholung und Ausweichen.**

| Zeitpunkt des Fehlers | erlaubt |
|---|---|
| nachweislich nicht gesendet | freigeben, dann höchstens ein neuer Versuch mit eigener Reservierung |
| gesendet, Ausgang unbekannt | keine Wiederholung; Betrag bleibt voll gebucht |
| erste Zeichen schon beim Nutzer | keine Wiederholung |
| Ausweichen auf ein anderes Modell | nur wenn der Eigentümer beide als gleichwertig markiert hat und der Datenschutz beider geklärt ist |

**G4 Zweiter Provider.** Vorarbeit ist der Claude-Codec. `claude_readiness.py` nennt
acht offene Punkte, darunter Vertrag, Datenschutz und Budget. Solange einer offen
ist, bleibt der Eintrag im Register deaktiviert.

**G5 Neu erzeugen.** Neue Antwort als weitere Fassung derselben Frage mit eigener
Reservierung. Die alte Fassung bleibt. Braucht eine Migration und deshalb eine
eigene Freigabe.

Reihenfolge: G1, G2, G3, G5, G4. G1 bis G3 brauchen keine Migration.

## 4. Abnahme

- Zwei gleichzeitige Reservierungen können die Monatsgrenze nicht überschreiten (PostgreSQL-Test).
- Der Monatswechsel folgt UTC; eine offene Reservierung vom Vormonat zählt im Vormonat.
- Bei offenem Schalter entsteht keine Reservierung.
- Nach einem unklaren Ausgang gibt es keinen zweiten Aufruf, auch nicht bei einem anderen Provider.
- Die vorhandenen Wächter für Provider-Konstruktion und Ledger-Pflicht bleiben unverändert grün.

## 5. Eine einzelne bezahlte Staging-Anfrage: was fehlt

| Voraussetzung | Stand |
|---|---|
| Obergrenze für Anfragen und Betrag je Tag | im Code erzwungen; Werte in Render nicht geprüft |
| Notstopp | im Code vorhanden; auf Staging nicht vorgeführt |
| Eigene Zugangsdaten für Staging | nicht geprüft, kein Zugriff |
| Getrenntes Ledger je Umgebung | am 2026-12-07 beschlossen (ADR-022), nicht umgesetzt; gehostet ist der lokale Modus gesperrt |
| Unabhängiger Beleg der Datenbankidentität | fehlt (#447) |
| Laufender Stand entspricht dem freigegebenen | fehlt; Staging weicht ab (#934) |
| Freigabe des Eigentümers mit Betrag | fehlt |

Ergebnis: `NO_GO`, bis die fehlenden Punkte belegt sind.
