# VORNEQ

Web-Plattform für Suche, Wissen, KI-Chat und eigene Dokumente auf Persisch, Deutsch und Englisch. Jede Antwort im KI-Chat nennt ihre Quelle oder sagt, dass es keine gibt.

Technik: Django 5.2, PostgreSQL, serverseitige Templates und JavaScript ohne Framework. Betrieb auf Render.

## Datenschutz

Dieses Repository ist öffentlich. Persönliche Daten, Zugangsdaten und Schlüssel gehören nicht in Dateien, Commits, Issues oder Pull Requests.

## Aufbau

| Pfad | Inhalt |
|---|---|
| `apps/` | Fachliche Apps, darunter `ai_core` (Chat), `ai_ledger` (KI-Budget), `core` (Identität und Register), `documents`, `memory` |
| `marketplace/`, `library/` | Marktplatz und Bibliothek |
| `config/` | Einstellungen, URLs, Startseite, `/health/` |
| `templates/`, `assets/`, `locale/` | Oberfläche und Übersetzungen |
| `scripts/`, `.github/workflows/` | Build, Prüfungen, Deploy |
| `docs/` | Dokumentation und Entscheidungen (`docs/adr/`) |

## Einstieg

- [Lokale Einrichtung](docs/setup.md)
- [Betriebsstand](docs/OPERATIONS_STATE.md)
- [Entwicklung einer App](docs/developer-guide.md)
- [Sicherheitsgrundlagen](docs/security-baseline.md)
- [Navigation einzelner Seiten](docs/standalone-navigation.md)

## Änderungen und Deploy

Änderungen kommen über Pull Requests nach `main`. Merge und Deploy brauchen jeweils eine eigene, an den Commit gebundene Freigabe des Eigentümers. Der einzige Deploy-Weg ist der Workflow `deploy.yml` (Issue #448).

Viele Dokumente unter `docs/` beschreiben einen datierten Stand. Sie sind keine Freigabe und können überholt sein.
