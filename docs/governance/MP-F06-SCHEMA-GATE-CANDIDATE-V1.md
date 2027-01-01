# MP-F06: Schema-Prüfung vor dem Deploy (Kandidat V1)

Stand: 2027-01-01. Status: **lokal gebaut, nicht aktiv**, `MP_F06_OPERATIONAL_QUALIFICATION = NOT_QUALIFIED`. Kein Workflow ruft das Gate auf, `deploy_control.py` ist unverändert. Alle Holds bleiben bestehen.

## Frage und Antwort

Passt die Datenbank, die der Dienst benutzt, zu dem Commit, der ausgerollt werden soll? Das Gate verbindet drei Quellen. Fehlt eine, ist sie veraltet oder widerspricht sie einer anderen, lautet das Ergebnis `DENY` mit einem festen Code.

| Quelle | Belegt | Herkunft |
|---|---|---|
| GitHub | Migrationsdateien des Commits, Identität der Läufe, Prüfsumme der Nachweise, Kommentare des Eigentümers | REST-API |
| Receipt | Migration lief für genau diesen Commit vollständig durch | Artefakt des Migrationslaufs |
| Verification | Tabellen, Spalten, benannte Constraints und Indizes sind jetzt vorhanden | Artefakt eines nur lesenden Jobs **im selben Deploy-Lauf** |

Ein erfolgreicher Workflow-Lauf allein reicht nicht. `/health/` kann nur ablehnen: Der HTTP-Status zählt nicht, „ok“ gilt nie als Nachweis. Verwendet wird allein die Angabe, mit welcher Datenbank der laufende Dienst verbunden ist.

## Bausteine

| Datei | Aufgabe |
|---|---|
| `scripts/schema_gate.py` | Entscheidung; nur Standardbibliothek, kein Datenbankzugang, nur lesende API-Aufrufe |
| `scripts/schema_gate_targets.json` | erwartete Datenbanken je Umgebung, **alle Werte `null`** |
| `apps/core/management/commands/schema_gate_evidence.py` | schreibt Receipt oder Verification; Transaktion ist `READ ONLY` |
| `config/tests/test_schema_gate.py` | Abnahmetests |

Das Manifest entsteht aus dem Git-Baum des Commits: jede Datei unter `*/migrations/` mit ihrer Blob-ID, dazu `requirements.txt`. Der Commit bestimmt also, was nötig ist, nicht der Nachweis. Neue Migrationen brauchen keine Änderung am Gate. Für #967 gehören `marketplace 0003` und `core 0012` automatisch dazu.

## Was gebunden ist

| Anforderung | Prüfung | Code bei Abweichung |
|---|---|---|
| Repository | fester Name in Nachweis und Lauf, kein Fork | `WRONG_REPOSITORY`, `RUN_UNTRUSTED` |
| Commit | Nachweise und neuester Migrationslauf der Umgebung | `WRONG_COMMIT` |
| Umgebung | Nachweis, Workflow-Datei, Freigaben | `WRONG_ENVIRONMENT` |
| Datenbank | Name, Render-ID, Cluster-Hash festgelegt; Timeline gleich; laufender Dienst nutzt dieselbe | `TARGET_NOT_PINNED`, `WRONG_DATABASE`, `DATABASE_RESTORED`, `LIVE_DATABASE_…` |
| Manifest | selbst berechnet, mit beiden Nachweisen verglichen | `MANIFEST_MISMATCH`, `REQUIRED_INCOMPLETE` |
| Migrationen | vollständig in Receipt **und** Datenbank, beide gleich, nichts darüber hinaus | `RECEIPT_INCOMPLETE`, `MIGRATION_MISSING`, `DATABASE_CHANGED_SINCE_RECEIPT`, `DATABASE_AHEAD` |
| Schema | nichts fehlt | `SCHEMA_MISMATCH` |
| Herkunft | Lauf auf `main`, vom Eigentümer gestartet (Konto-ID), Artefakt mit SHA-256 von GitHub | `RUN_UNTRUSTED`, `ARTIFACT_UNTRUSTED`, `RUN_MISMATCH` |
| Aktualität | Receipt höchstens 24 Stunden, Verification höchstens 10 Minuten, nichts aus der Zukunft | `RECEIPT_STALE`, `VERIFICATION_STALE`, `EVIDENCE_FROM_FUTURE` |
| Freigaben | Migration und Deploy getrennt, nicht widerrufen | `MIGRATION_NOT_AUTHORIZED`, `MIGRATION_AUTHORIZATION_REVOKED` |
| Holds | `LIVE_RELEASE_HOLD` und `ARCHITECTURE_FREEZE` für genau diesen Commit aufgehoben; Schweigen heißt aktiv | `HOLD_ACTIVE`, `HOLD_UNCLEAR` |
| Gleichzeitigkeit | kein anderer Deploy der Umgebung, keine laufende Migration | `DEPLOY_RUNNING`, `MIGRATION_RUNNING` |

Vorgeschlagene Kommentare des Eigentümers, **noch nicht beschlossen**:

```text
OWNER-AUTH-MIGRATE <ID> <staging|production> @ <sha>
OWNER-AUTH-MIGRATE-REVOKE <ID>
OWNER-HOLD <NAME> LIFTED <staging|production> @ <sha>
OWNER-HOLD <NAME> ACTIVE
```

`FINANCIAL_OPERATIONAL_HOLD` liest das Gate nicht. Ein `ALLOW` hebt ihn nicht auf und erlaubt keine Zahlungen.

## Bedrohungen

| Angriff oder Fehler | Schutz | Rest |
|---|---|---|
| Gefälschter Nachweis | Nur Artefakte zweier fester Workflows auf `main`, Prüfsumme von GitHub | Wer `main` ändern kann, kann auch den Workflow ändern. Davor steht die Merge-Steuerung |
| Alter Nachweis erneut verwendet | Lauf, Versuch, Commit und Zeit müssen zum Lauf passen, den GitHub nennt | – |
| Datenbank zurückgespielt | Verification im Deploy-Lauf; Timeline und Migrationsliste gegen Receipt | **Bis zu 10 Minuten zwischen Prüfung und Start bleiben offen** |
| Falsche Datenbank migriert | Festgelegte Identität und Abgleich mit dem laufenden Dienst | Für `ai_ledger` meldet der Dienst keine Identität |
| Token fließt ab | Umleitung zum Speicher wird ohne Token aufgerufen | – |
| Nachweis verrät Interna | keine Zeilen, Benutzer oder Adressen; Cluster nur als Hash | Datenbankname und Render-ID stehen schon in `/health/` |
| Übergroßer oder mehrdeutiger Inhalt | Größengrenzen, genau eine Datei, genaue Schlüssel, keine doppelten Schlüssel | – |
| Hold oder Widerruf während der Prüfung | Kommentare werden zuletzt gelesen, die Deploy-Freigabe danach noch einmal | Sekunden bis zum Aufruf des Hooks |
| **Deploy am Gate vorbei** | keiner | Render-Dashboard und Render-API fragen das Gate nicht. Laut Audit vom 2026-12-22 liefen 67 von 72 zugeordneten Deploys ohne passende Freigabe |

## Vertraulichkeit der Nachweise

Artefakte und Logs dieses Repositorys sind öffentlich. Deshalb gilt:

1. **Erlaubte Felder:** Jede Ebene hat genaue Schlüssel, zusätzliche Felder werden abgelehnt. Jedes Textfeld hat ein enges Alphabet. Eine Verbindungsadresse, ein Hostname oder eine Fehlermeldung passt in keines.
2. **Vor dem Schreiben:** Das Kommando vergleicht alle Werte mit den Passwörtern der Verbindungen, dem `SECRET_KEY` und Umgebungsvariablen, deren Name auf ein Geheimnis deutet. Bei einem Treffer wird nichts geschrieben und der Wert nicht genannt.
3. **Fehler:** Datenbankfehler erscheinen nur mit ihrem Typ, denn die Meldung des Treibers nennt Host und Benutzer. Ablehnungen nennen Codes und geprüfte Namen.
4. **Tests:** Eindeutige künstliche Werte statt der echten Zugangsdaten der Testdatenbank. Ein fehlgeschlagener Test druckt weder Wert noch Nachweis.

Grenze: Ein Passwort unter zwölf Zeichen wird nur als ganzer Wert erkannt, weil es einem öffentlichen Namen gleichen kann. In der CI ist es der Produktname.

| ID | Fall | Test |
|---|---|---|
| SG-C01, C02 | öffentlicher Projekt- und Datenbankname | `test_sgc01_sgc02…` |
| SG-C03 bis C05 | Zugangsdaten in jedem Textfeld beider Nachweise | `test_sgc03…`, `test_sgc04…`, `test_evidence_names_no…` |
| SG-C06 | zusätzliche Felder auf jeder Ebene | `test_sgc06…` |
| SG-C07 | Fehler von GitHub und der Datenbank | `test_sgc07…` (zwei Tests) |
| SG-C08 bis C15 | fehlende Migration, falsche Datenbank, fehlender Index, falscher Commit, veraltet, verändert, gleichzeitig, widerrufen | AT 2, 5, 14, 7, 8, 9, 17, 18 |

## Abnahmetests

`AT-nn` entspricht der Nummer in der Anweisung des Eigentümers vom 2027-01-01.

| Nr. | Fall | Test in `test_schema_gate.py` |
|---|---|---|
| 1 | gültig | `test_at01…`, dazu echte PostgreSQL-Probe |
| 2, 3, 4 | fehlende, unvollständige, fehlgeschlagene Migration | `test_at02…` bis `test_at04…` |
| 5, 6, 7 | falsche Datenbank, Umgebung, falscher Commit | `test_at05…` bis `test_at07…` |
| 8 | veraltet | `test_at08…` |
| 9, 10 | gefälscht, wiederverwendet | `test_at09…`, `test_at10…` |
| 11 | Manifest weicht ab | `test_at11…` |
| 12, 13 | GitHub nicht erreichbar, verweigert | `test_at12…`, `test_at13…` |
| 14 | Schema weicht trotz Receipt ab | `test_at14…`, echte Probe mit fehlendem Index |
| 15 | `/health/` 200 trotz fehlender Tabellen | `test_at15…`, echte Probe |
| 16 | Datenbank zurückgespielt | `test_at16…`, echte Probe mit `pg_restore` |
| 17 | gleichzeitige Deploys | `test_at17…` |
| 18 | Freigabe widerrufen | `test_at18…` (Migration und Deploy) |
| 19 | Hold aktiv | `test_at19…`, `test_hold_set_while…` |
| 20 | unerwartet oder fehlerhaft | `test_at20…` |

Alle GitHub-Antworten in den Tests sind künstlich. Am 2027-01-01 wurden echte Läufe, Artefakte und Bäume dieses Repositorys nur lesend verglichen: Die benutzten Felder gibt es, auch `digest` und `head_repository`. Dabei fiel auf, dass `updated_at` alter Läufe Monate nach ihrem Ende liegt. Das Gate benutzt deshalb das Ende des Jobs `migrate`. Ein vollständiger Ablauf gegen die echte API ist **nicht** geprüft.

## Grenzen

- Zurzeit ergibt jede echte Anfrage `DENY`: Die Datenbanken sind nicht festgelegt und beide Migrations-Workflows sind absichtlich gesperrt.
- Kein Migrations-Workflow migriert den Alias `ai_ledger` ausdrücklich. Das Gate verlangt ihn.
- Jeder Deploy braucht einen Migrationslauf für seinen Commit, auch ohne neue Migration.
- Ein Commit, der älter ist als die Datenbank, wird abgelehnt (`DATABASE_AHEAD`). **Das trifft auch eine dringende Rückkehr zum alten Code**, auf die der Rückweg von #967 setzt. Dafür braucht es vor der Aktivierung eine eigene, freigegebene Regel.
- Ist der laufende Dienst nicht erreichbar, wird abgelehnt.
- Datentypen, Standardwerte, unbenannte Constraints und Trigger werden nicht verglichen.
- Migrationen aus Paketen sind nur über `requirements.txt` gebunden.
- Zusammengefasste Migrationen (`replaces`) sind nicht vorgesehen; im Repository gibt es keine.
- Wer Kommentare löschen darf, kann einen Hold oder Widerruf löschen. Das gilt schon für die bisherige Deploy-Freigabe.

## Zeitangabe im Commit `62c04b94`

Der veröffentlichte Commit nennt 05:00 Uhr (+01:00). GitHub wertete ihn schon um 04:17:21 Uhr aus. Die Angabe lag also rund 43 Minuten in der Zukunft, weil das Datum beim Erstellen von Hand gesetzt wurde. Inhalt und SHA sind davon nicht berührt, die Historie bleibt unverändert.

Folge: Zeitangaben in Commits sind Behauptungen des Erstellers und kein Nachweis. Das Gate benutzt sie nicht. Es vergleicht die Zeiten der Nachweise mit denen der GitHub-Läufe und lehnt Nachweise aus der Zukunft ab.

## Aktivierung

Jeder Schritt braucht eine eigene Freigabe. Bis Schritt 5 ändert sich an echten Deploys nichts.

1. Unabhängige Prüfung dieses Kandidaten, danach eigener PR.
2. Eigentümer entscheidet über die Kommentarformate, die Liste der Holds und die Regel für die Rückkehr zu altem Code.
3. Identität der Datenbanken feststellen (C02, #447) und in `schema_gate_targets.json` eintragen.
4. Workflows, eigener PR: Migrations-Workflows schreiben nach `migrate` für beide Aliase das Receipt. `deploy.yml` erhält einen Job mit eigener Umgebung und einer Datenbankrolle, die nur `django_migrations` lesen darf; mehr war in der Probe nicht nötig. Der Deploy-Job behält keinen Datenbankzugang.
5. `deploy.yml` lädt auch `schema_gate.py` und die Zieldatei, `deploy_control.py trigger` ruft `authorize_release` auf. Ohne diese Änderung am `sparse-checkout` würde ein Import den Deploy abbrechen.
6. Probe auf Staging mit absichtlich fehlender Migration: Das Gate muss ablehnen.

## Reihenfolge mit #967

Das Gate kommt zuerst nach `main`. Danach wird #967 auf den neuen Stand gebracht, denn der ausgerollte Commit muss das Kommando für die Nachweise enthalten. Dann Migration, Prüfung, Deploy, je mit eigener Freigabe. #967 selbst braucht für das Gate keine Änderung.
