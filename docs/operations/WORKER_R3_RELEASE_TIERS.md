# Image Worker – Freigabestufen und Nachweise G0/G1

Stand 18.12.2026 · Entwurf zu [#881](https://github.com/13640226/VORNEQ/issues/881) · Basis `a69f5fa1204f02ac6c8a0292d2ddad932f988b6e`

Der Eigentümer hat OD-G-01 bis OD-G-12 auf Entwurfsebene bestätigt. G0 dokumentiert Beobachtungen. G1 beschreibt die angestrebten Verträge. Die bestehenden Regeln in [OPS02 FIX-C3](../OPS02_FIX_C3_WORKER_DEPLOYMENT_GOVERNANCE.md), [#448](https://github.com/13640226/VORNEQ/issues/448) und das [Qualifikationsregister](../audits/r3e-a-v2/R3E_QUALIFICATION_REGISTER_V2.md) gelten weiter. Bei Konflikten bleibt die Freigabe gesperrt.

- LIVE_RELEASE_HOLD = PRESERVED
- FINANCIAL_OPERATIONAL_HOLD = PRESERVED (Vorgabe, effektiver Zustand nicht vollständig belegt)
- T0_DEPLOYMENT = HOLD_PENDING_QUALIFICATION
- T1_PROCESSING = NO_GO
- T2_PAID_PROCESSING = NO_GO
- T3 = offen

## G0-A – Archivregister

Fünf Original-ZIPs erneut aus Actions geladen. Für jedes Archiv wurden der GitHub-Digest, die beiden Einträge manifest.json und SHA256SUMS, der interne SHA-256, Laufnummer, Vollständigkeit, Anzahl und PASS-Ergebnisse geprüft. 21 unterschiedliche Testkennungen auf vier Kandidaten. Keine erneute Testausführung. Die ersten PRs können einen synthetischen Merge-Checkout ausweisen. Die Baumangabe stammt jeweils aus dem Manifest. Kein unabhängiger Nachweis des aktuellen main-Baums.

Privates Sicherungspaket VORNEQ-G0-20261218.zip mit Originalbytes und index.json, SHA-256 `3ef2b5154bb16f293ff5c93b3a362dcaebe18debc6f80d707011c1534dc6013a`. Die öffentliche PR enthält ausschließlich den geprüften Katalog und den Entwurf. Die Archive enthalten synthetische LAB-Metadaten, Testnamen, teilweise Quellpfade, Prüfsummen und Schrittresultate. Keine Freigabe der Rohdateien. Vorgesehener GitHub-Ablageort nach Prüfung und gesonderter Freigabe des Veröffentlichungsumfangs ist ein versioniertes Release im selben Repository unter dem vorgeschlagenen Tag worker-lab-evidence-20261218. Vorher Berechtigungen, Aufbewahrung und Löschschutz klären. Nach Ablage erneut herunterladen und gegen diesen Katalog prüfen. Keine Tags oder Releases erstellt. Private Kopie bis zum erfolgreichen Wiederabruf behalten. Ein Hash ersetzt weder die Datei noch unabhängige Verwahrung.

### PR #877 · [Lauf 50199783573](https://github.com/13640226/VORNEQ/actions/runs/50199783573) · Versuch 1

- Artefakt 17181884770, Ablauf 2026-12-25T01:17:41Z
- Kandidat `41e23ab0a96e66ec8d48bd07f8cda5ab04d34073`
- Checkout `621b7651fb739cae6b0a8f6cbfcacc49c5048a10`
- Baum `6ee2e7dffa76626a01164d796c565858e30176c1`
- ZIP SHA-256 `5068eaf3996e4fbeddfda997d55bab7eabf9e1f5f80b8397dd3917d8ac388737`
- Manifest SHA-256 `5485a0de7469caacab8b36afe67d06049acbbb18bad5fde7dd8d331e81cd4936`
- PASS (6) `LAB-CHECKOUT-IDENTITY`, `LAB-PG-CONNECTIVITY`, `LAB-PG-VERSION`, `LAB-PG-FSYNC`, `LAB-PG-SYNCHRONOUS-COMMIT`, `LAB-PG-IDENTITY`

### PR #878 · [Lauf 50206238988](https://github.com/13640226/VORNEQ/actions/runs/50206238988) · Versuch 1

- Artefakt 17186816638, Ablauf 2026-12-25T02:03:49Z
- Kandidat `338a92acf39165f45d08456bfe68e127f9f8ce8f`
- Checkout `941bce0cce274fe686e2c97ead40798f2a2e45a2`
- Baum `eb79c3c5ffd7635525878f4ea65322d29903094c`
- ZIP SHA-256 `8c114a8cfa3fe08e9bc60916bd3a92b3a8a4ee6144d699c1857cb6ce2849ba65`
- Manifest SHA-256 `eba132c5ee0e2e9d9ce16b18d65c38d690b13f56244706c9c9e0e4046e70166b`
- PASS (6) `LAB-RECOVERY-CHECKOUT`, `LAB-RECOVERY-DATABASE-IDENTITY`, `LAB-RECOVERY-PG18-DURABILITY`, `LAB-RECOVERY-COMMITTED-ROW`, `LAB-RECOVERY-ROLLBACK`, `LAB-RECOVERY-RESTORE-READBACK`

### PR #879 · [Lauf 50210919538](https://github.com/13640226/VORNEQ/actions/runs/50210919538) · Versuch 1

- Artefakt 17188452393, Ablauf 2026-12-25T02:38:20Z
- Kandidat `26a0a64927cc9e26029acff968d6510f113ed44e`
- Checkout `aee85651edf3f8154ff2898616957a38607c6b6f`
- Baum `c16329a35589483d5ffebfbc9034de3dcbf16dfc`
- ZIP SHA-256 `24143f3b29aa9630c1cee6a69132b723f2d5b577c51e54f5d8a8b0d7ead6ba4a`
- Manifest SHA-256 `b6f493968189d5e3f0c0f1abee641dc8d246a48b8a343b900ed81a25a79616d0`
- PASS (7) `LAB-SCHEMA-CHECKOUT`, `LAB-SCHEMA-ENVIRONMENT`, `LAB-SCHEMA-SOURCE-IDENTITY`, `LAB-SCHEMA-PROTOTYPE-SETUP`, `LAB-SCHEMA-R3B-SETUP`, `LAB-SCHEMA-R3B-COMPLETION`, `LAB-SCHEMA-CATALOG-READBACK`

### PR #882 · [Lauf 50224852818](https://github.com/13640226/VORNEQ/actions/runs/50224852818) · Versuch 1

- Artefakt 17194948227, Ablauf 2026-12-25T04:29:43Z
- Kandidat `baf720a2e37d47cd9bd7a685edc1e62daa6e3c63`
- Checkout `baf720a2e37d47cd9bd7a685edc1e62daa6e3c63`
- Baum `104fbd190f5fd72700078b69e72fe6cf84e52edc`
- ZIP SHA-256 `00780c486e478d5abcbc2d26285dfa7418b87e4cec61e354eed82df6c01f75c4`
- Manifest SHA-256 `94785b28943b610e5a210b407a36874d70a60c28c17f8ceeebf1ee3afc1905b7`
- PASS (1) `LAB-DURABLE-COMMITTED-RECEIPT-RECOVERY`

### PR #882 · [Lauf 50224852818](https://github.com/13640226/VORNEQ/actions/runs/50224852818) · Versuch 1

- Artefakt 17193494982, Ablauf 2026-12-25T04:29:07Z
- Kandidat `baf720a2e37d47cd9bd7a685edc1e62daa6e3c63`
- Checkout `baf720a2e37d47cd9bd7a685edc1e62daa6e3c63`
- Baum `104fbd190f5fd72700078b69e72fe6cf84e52edc`
- ZIP SHA-256 `4a2be63af043a9188429b9e89b0d427367b92b8e44fa6cefdaf8eab81f0052b8`
- Manifest SHA-256 `293237081637719835c581464a30a8031caaad53c9f45c5e5f8a55dc8ed31ba0`
- PASS (1) `LAB-DURABLE-RETAINED-BARRIER-RECOVERY`

## G0-B – Versionsüberwachung

| Ziel | Letzter beobachteter Live-Commit | Bewertung |
|---|---|---|
| Staging Web | 3433d28ee26e28ea5cf47db33df734b616c8d089 | vor #882 |
| Production Web | 3433d28ee26e28ea5cf47db33df734b616c8d089 | identisch mit Staging |
| Staging Image Worker | 579856048e86c8fe462f3fccac185f8c83262309 | abweichend, HOLD |

Render meldete Auto Deploy für alle drei Dienste aus. Die Production-Zuordnung wurde anhand der Dienstmetadaten bestätigt, einschließlich des historisch abweichenden Hostnamens. Der Web-Unterschied zu main umfasst den LAB-Workflow #882. Für main waren [CI](https://github.com/13640226/VORNEQ/actions/runs/50227690246) und [Security Audit](https://github.com/13640226/VORNEQ/actions/runs/50227690193) erfolgreich. Kein aktueller Worker-Preflight für diese Basis aus dem früheren Lauf ableitbar.

Auf dem Eigentümergerät meldete gh 2.100.0 bei der Anmeldeprüfung für github.com Exit 1. Keine Anmeldedaten geändert. Die Suche nach geplanten Aufgaben mit VORNEQ oder Drift im Namen lieferte keinen Treffer. Andere Zeitgeber bleiben ungeprüft. Einmaliger Abgleich über GitHub und Render erfolgreich, automatische Überwachung nicht bestätigt.

Wiederanlauf erst nach erfolgreicher lokaler Authentifizierungsprüfung durch den Eigentümer. Ohne Zugangsdatenänderung kann ein öffentlicher lesender Referenzabruf als gesonderter Vergleich dienen. Je Ziel Dienstidentität, erwarteten freigegebenen SHA, tatsächlichen Live-SHA und Zeitpunkt getrennt prüfen. Fehlende, alte oder widersprüchliche Daten als UNKNOWN melden. Alarmweg und zwei aufeinanderfolgende geplante Läufe einschließlich eines synthetischen Fehlers belegen. Keine automatische Angleichung oder Auslösung eines Deployments.

## G0-C – Inventar und Kostenmodell

Ein Projekt, ein pausierter Blueprint, keine Render Workflows im abgerufenen Bestand, zwei Webdienste und ein Hintergrunddienst. Elf verfügbare PostgreSQL-18-Instanzen mit jeweils rund 256 MiB RAM, HA laut Metadaten aus. Fünf mit 15 GB, sechs mit 1 GB, insgesamt 81 GB bereitgestellt. Zwei verfügbare Key-Value-Dienste. Bezeichnungen unten sind Funktionskürzel. Zweck aus dem Namen abgeleitet. Keine Dateninhalte oder Umgebungsvariablen abgerufen.

| Ressource | Plan | PG-GB | RAM-Spitze MiB | Verbindungen Spitze | USD/Monat Modell |
|---|---|---:|---:|---:|---:|
| dr-restore | 0.1c-256mb | 1 | 48.7 | 0 | 6.30 |
| production-db | 0.1c-256mb | 15 | 52.0 | 1 | 10.50 |
| staging-db | basic_256mb | 1 | 82.9 | 2 | 6.30 |
| ai-ledger | basic_256mb | 1 | 39.9 | 1 | 6.30 |
| production-db-copy | 0.1c-256mb | 15 | 38.6 | 1 | 10.50 |
| production-db-copy-copy | 0.1c-256mb | 15 | 49.8 | 0 | 10.50 |
| production-db-copy-3 | 0.1c-256mb | 15 | 43.3 | 0 | 10.50 |
| staging-db-copy | basic_256mb | 1 | 39.5 | 0 | 6.30 |
| staging-db-copy-2 | basic_256mb | 1 | 40.1 | 1 | 6.30 |
| production-db-copy-4 | 0.1c-256mb | 15 | 40.2 | 0 | 10.50 |
| staging-db-copy-3 | basic_256mb | 1 | 40.4 | 0 | 6.30 |
| staging-redis | free | – | 3.0 | 1 | 0 |
| production-redis | 256mb | – | 3.7 | 1 | 10 |

Je Ressource Maximum der zurückgegebenen Stichproben im Standardfenster von etwa einer Stunde bei 300 Sekunden Auflösung. Key Value mit ca. 25 und 256 MiB Limit. Speicherwerte zeigen Arbeitsspeicher, keine Datenträgerbelegung. Verbindungen belegen keine konkrete Anwendung. Zwei Kopien hatten Verbindungen. Auch ein Nullwert erlaubt keine Löschentscheidung.

Rechenannahmen für einen ganzen Monat gemäß [Render-Preisen](https://render.com/pricing) und [Planbezeichnungen](https://render.com/docs/compute-plans), Altpläne zum vergleichbaren Listenpreis. PostgreSQL 11 × 6 USD plus 81 × 0,30 USD = 90,30 USD. Key Value 10 USD. Drei Dienste zu je 7 USD bei je einer Instanz ergeben zusammen 121,30 USD. Die sieben Kopien entsprechen davon 60,90 USD. Abrechnung, Laufzeiten, Steuern, Rabatte, Workspace, Netzwerk und Zusatzleistungen offen. Keine zugesicherte Einsparung.

Abhängigkeiten vor jeder Änderung mit dem Betreiber je Ressource zuordnen. Für Web und Worker sind Anwendung, Queue, Cache und Ledger jeweils separat zu belegen. Für DR und Kopien zusätzlich Quellbezug, letzte Wiederherstellungsprobe, Aufbewahrungsfrist, Hintergrundaufgaben und Rückfallabhängigkeit erfassen. Verbindungszahlen und Namen reichen dafür nicht. Keine Datenbank ist als unabhängige Receipt Authority qualifiziert. Keine Löschung, Umwidmung oder Beschaffung.

## G1 – Freigaben und Grenzen

| Stufe | Zulässiger Umfang nach eigener Freigabe | Nachweis vor Übergang |
|---|---|---|
| T0 | Nur ruhender Code auf dem Staging-Worker | Alle Kriterien unten, Eigentümer startet ausschließlich den genehmigten Pfad |
| T1 | Synthetische Aufträge in isoliertem Staging mit lokalem Mock | Eigene Verarbeitungserlaubnis, getrennte Testqueue, Ablauf und Widerruf, Wiederherstellung und Stopp geprüft, keine echte Provider-Berechtigung |
| T2 | Einzeln begrenzte kostenpflichtige Verarbeitung im genehmigten Umfeld | Zusätzliche Finanzentscheidung, nachgewiesene wirksame Obergrenzen, Reservierung, Zuordnung und Abrechnung je Operation, Alarmweg und Stopp geprüft |
| T3 | Geprüfte Erweiterung auf mehrere Instanzen und höhere Last | Last- und Wiederanlauftests, Mandantentrennung, unabhängige Verwahrung und Kapazitätsentscheidung erneut prüfen |

Jeder Übergang erfordert eine neue Entscheidung. Mandantentrennung gilt bereits ab dem ersten mandantenbezogenen Datensatz. Kein Produktions-Worker ist hier freigegeben.

### T0 – verbindliche Prüfliste für einen späteren Antrag

Alle Punkte sind offen, soweit kein frischer Nachweis für denselben Kandidaten vorliegt. Vor dem Start müssen 1–7 erfüllt sein. 8 entscheidet über den Abschluss. Die Freigabe des Entwurfs allein erfüllt keinen Punkt.

1. Geltende C3-Regeln und alle offenen Voraussetzungen aus #448 und #881 prüfen. Eine Änderung des zulässigen Pfads braucht gesonderte Prüfung und Zustimmung. Bis dahin bleibt jeder bestehende Blocker wirksam.
2. Exakter geschützter main-Commit, Baum und Herkunft des Builds, erforderliche CI, Sicherheitsprüfung, gleiches Staging-Web-Release, Schema- und Wiederherstellungsnachweis. Änderungen gegenüber der aktiven Worker-Version vollständig prüfen. Keine implizite Migration.
3. Der Betreiber belegt für alte und neue Instanzen einschließlich gemeinsam geerbter Berechtigungen den Ausschluss realer Provider- und Zahlungswege. Keine Schlüsselwerte protokollieren. Kein Zugriff auf produktive Aufträge oder Finanzmutationen. Unsicherheit sperrt den Start.
4. Vollständiges vertrauenswürdiges Inventar, nachgewiesener Stillstand alter Pfade, externe dauerhafte Sperre gegen Wiederanlauf und Verarbeitung, keine laufenden oder unbekannten bezahlten Aufträge und keine offenen Reservierungen. Sperre während des gesamten Wechsels erhalten.
5. Isolierter Test mit synthetischer Queue für Start, Neustart, fehlende, abgelaufene und widerrufene Erlaubnis sowie nicht erreichbare Entscheidungskomponente. Je Fall null übernommene Aufträge, null externe Aufrufe, null finanzielle Änderungen. Unabhängige Beobachtung vor und nach jedem Test erforderlich.
6. Geprüfter Rückweg auf eine nachweislich ruhende Version. Frühere Live-Version allein genügt nicht. Rückfall ohne Wiederöffnung, ohne erneute Verwendung alter Grants und mit unveränderten Sperren im LAB prüfen.
7. Unabhängig verwahrter, dauerhaft einmalig verbrauchbarer Freigabenachweis mit exklusivem Dienstslot gemäß C3. Eigentümerentscheidung gebunden an Dienst, Umgebung, exakten SHA und Evidenzdigest. Vorgaben zu Aktualität, Widerruf und Einmaligkeit unverändert anwenden. Kein Web-Hook als Ersatz. Unklarer Ausgang sperrt Wiederholung.
8. Nach dem Wechsel Dienst, Build, neue und alte Instanzen, Stoppzustand und unveränderte Queue-/Ledger-Zähler unabhängig abgleichen. HOLD-Log ergänzend erfassen. Bei Abweichung gesperrt bleiben, Vorfall melden und kontrolliert abgleichen. Kein automatischer Wechsel zu T1.

### Vertrag für Verarbeitungssperre und Wiederherstellung

Ohne eindeutige aktuelle Entscheidung gilt CLOSED. OPEN gilt ausschließlich im genehmigten Umfang bis zum festgelegten Ende. RECONCILIATION_REQUIRED sperrt neue Arbeit bis zum belegten Abschluss des Abgleichs. In T0 bleibt die Verarbeitung immer CLOSED. Vor der Übernahme in T1/T2 müssen gültige Entscheidung und Übernahme konsistent gebunden sein. Alte Instanzen dürfen keine neue Generation verwenden. Externe Durchsetzung muss auch bei Ausfall des Workers nachgewiesen sein.

Sperrgeneration, Wiederherstellungsgeneration und Vertrauensepoche getrennt führen. Vor Wiederanlauf nach Restore bleiben alle Freigaben gesperrt. Aktuellen Stand außerhalb des wiederhergestellten Bestands vergleichen, Widerrufe und offene Verpflichtungen abgleichen und eine neue Generation sowie eine neue Entscheidung verlangen. Ein noch zeitlich gültiger alter Grant bleibt unwirksam. Uhrzeit allein genügt nicht.

### Dauerhafte Belege und Finanzkontrolle

Stabile Anwendungs-ID und Idempotenzschlüssel je Mandant und Operation mit eindeutiger Zuordnung zum Versuch. Beleg enthält Dienst, Umgebung, Version, Entscheidung, Generationen, Zeit, Budgetbezug und nachvollziehbare Zustandsfolge. Zustände der Reservierung, Versandabsicht, bestätigten Ausführung und Abrechnung getrennt halten. Ein fehlender Beleg beweist keine Nichtausführung. Bei UNKNOWN keine automatische Wiederholung oder Freigabe der Reservierung. Externen Verbrauch und lokale Buchung einzeln abgleichen, Abweichungen eskalieren.

Unveränderliche Historie für normale Rollen, getrennte Schreib- und Leserechte, prüfbare Integrität, unabhängige Verwahrung und Wiederherstellungsprobe mit gemessenem RPO/RTO vor Betriebsfreigabe. Ein Schema in einer vorhandenen Datenbank bleibt eine zu prüfende Option. Gemeinsame Administratoren und Backups dokumentieren. Ein Zeitstempel bestätigt keine Ausführungsberechtigung.

Merge, Deployment, Verarbeitung, Budget, Wiederherstellung und Risikoannahme bleiben getrennte Entscheidungen. Die Zulassung eines Provider-Auftrags prüft den genehmigten Rahmen pro Vorgang. Eine gesonderte Eigentümervorgabe pro Auftrag bleibt bindend. Vor T2 nur synthetische Tests. Warnschwellen allein genügen nicht als Kostenobergrenze. Abrechnung anhand externer Belege überprüfen.

### Notstopp und Rückfall

Bei unklarer Identität, verlorener Sperre, unerklärter Last oder Budgetabweichung stoppt der zuständige Betreiber die Zulassung neuer Arbeit über den geprüften unabhängigen Sperrpfad. Laufende und unklare Vorgänge einzeln sichern und abgleichen. Eigentümer benachrichtigen, Zeitpunkt und Belege festhalten. Fehlt ein nachgewiesener Stoppweg, bleibt die Freigabe gesperrt. Ein Code-Rückfall macht weder Zahlungen noch Datenänderungen rückgängig. Wiederaufnahme nur nach erneuter Prüfung und Eigentümerentscheidung.

### D2 – gemeinsame Prüfung mit historischen Kennungen

| ID | Bereich und bisheriger Stand | Erforderlicher Nachweis auf einem Kandidaten |
|---|---|---|
| D2-01 | Identität, teilweise | Basis, Kandidat, tatsächlicher Checkout und Merge-Baum unabhängig vergleichen |
| D2-02 | Transaktionsausgang, offen | Identität und Ausgang auch bei nicht mehr verfügbarer XID und nach Wiederherstellung eindeutig oder gesperrt |
| D2-03 | Operation, teilweise #882 | Dieselbe ID über Neustart und Restore ohne doppelte Wirkung |
| D2-04 | Recovery, offen | Neue Generation, alte Entscheidungen bleiben gesperrt |
| D2-05 | Slots, offen | Exklusivität bei parallelen Instanzen und nach Neustart |
| D2-06 | Finanzen, offen | Synthetische Reserve, Verbrauch und Abrechnung je Operation konsistent |
| D2-07 | Widerruf, teilweise #882 | Widerruf nach Absturz und Restore wirksam |
| D2-08 | Unklarer Commit, teilweise #882 | Bestätigt, abgebrochen und unbekannt getrennt belegen |
| D2-09 | Sicherheitsprüfung, offen | Unabhängige Prüfung der Rollen, Grenzen und Auditbelege |
| D2-10 | Native Regression, teilweise | Identitäten aus allen relevanten LAB-Suiten gemeinsam ausführen |
| D2-11 | Allgemeine CI erfolgreich | Vollständigen Lauf mit Einzelresultaten und begründeten Auslassungen belegen |
| D2-12 | Artefakte, teilweise | Einheitliches Manifest mit Herkunft, Digests, Aufbewahrung und externem Prüfvermerk |
| D2-13 | Sperre, teilweise LAB #882 | Wiederanlauf mit erhaltener Sperre und separatem Hosted-Nachweis |
| D2-14 | Mandanten, offen | Zuordnung und Isolation vor und nach Restore identisch |

Stand 0/14 vollständig qualifiziert. Der nächste Prüflauf bindet alle Ergebnisse an denselben Kandidaten. Pro Test Soll, Ist, Lauf, Versuch, Status und Beleg dokumentieren. Historische Ergebnisse dienen der Zuordnung. Übersprungene Fälle bleiben offen. Separate Freigabe für LAB und Hosted-Prüfung erforderlich.

### Entscheidungen des Eigentümers auf Entwurfsebene

| ID | Entscheidung |
|---|---|
| OD-G-01 | Vier Stufen T0 bis T3 |
| OD-G-02 | Deployment und Verarbeitung getrennt |
| OD-G-03 | Verarbeitung und finanzielle Aktivierung getrennt |
| OD-G-04 | Ruhendes Update zuerst prüfen |
| OD-G-05 | Bis einschließlich T1 kein echter Provider-Zugang |
| OD-G-06 | Stabile anwendungsseitige Operationsidentität |
| OD-G-07 | D2 bündeln und alle historischen IDs erhalten |
| OD-G-08 | Neue Datenbank erst bei belegtem Bedarf prüfen |
| OD-G-09 | Zeitstempeldienst zurückstellen |
| OD-G-10 | Belege langfristig sichern |
| OD-G-11 | Render-Kosten ohne Löschung prüfen |
| OD-G-12 | HOLD erhalten, keine automatische Absenkung des Vertrauens |

### Offene Restrisiken

| Risiko | Zuständigkeit und Abschlussbeleg |
|---|---|
| Ablauf der fünf Archive und gemeinsame Verwahrung | Eigentümer prüft Zweitkopie, Rechte und Wiederabruf vor dem frühesten Ablauf |
| Unvollständige Drift-Überwachung | Betreiber belegt geplante Vergleiche und Alarmzustellung |
| Unbekannte Abhängigkeiten und Kosten | Betreiber ordnet Verbraucher, Abrechnung und Aufbewahrung je Ressource zu |
| Fehlendes unabhängiges Inventar, Sperre oder Receipt-System | Unabhängige Prüfung vor T0, bis dahin HOLD |
| Wiederbelebte Grants und offene Zahlungen | Wiederherstellungsprobe und Abgleich vor jeder einschlägigen Freigabe |
| Geteilte Verwaltung, Mandanten- und Schlüsselrisiken | Eigentümer dokumentiert Vertrauensgrenzen und prüft wirksame Trennung |

Keine dieser Rollenbezeichnungen belegt personelle Unabhängigkeit. Dieser Entwurf erteilt keine Betriebs-, Kauf-, Veröffentlichungs- oder Löschfreigabe.
