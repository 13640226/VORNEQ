# PR #943 — Unabhängiger Revision-Witness: Protokollentwurf V1

Datum: 2026-12-30. **DESIGN_ONLY / PROPOSED / OWNER_REVIEW_PENDING / NOT_IMPLEMENTED.** Kein Dienst, kein Schlüssel und kein Endpunkt wurde angelegt.

## 1. Zweck

Der Exact-Tip-Anchor bezeugt Ledger-Ereignisse. Intents, Leases, Fences und Nachweise sind keine Ledger-Ereignisse und können bei unverändertem Tip verschwinden. Der Witness bezeugt deshalb den gesamten Speicherzustand als monotone Revision. Er entscheidet nie über Autorisierungen und sieht nur Digests.

## 2. Zustand und Operationen

Je `store_id` hält der Witness genau zwei Werte: `confirmed = (Revision, Digest)` und optional `prepared = (Revision + 1, Digest)`.

| Operation | Bedingung (atomar und dauerhaft) | Wirkung |
|---|---|---|
| `head(nonce)` | – | signierter aktueller Stand |
| `prepare(confirmed, new)` | `confirmed` stimmt exakt, `new` ist die Folgerevision | setzt oder ersetzt `prepared` |
| `confirm(new)` | `prepared = new` oder bereits bestätigt | `confirmed = new`, `prepared` leer |

Es gibt keine Operation zum Senken, Löschen oder Zurücksetzen. `prepare` geschieht unter der Schreibsperre des Speichers; darum kann ein zweiter Schreiber eine lebende Ankündigung nicht ersetzen.

## 3. Bedeutung nach einem Abbruch

| Speicher | Witness | Bedeutung | Verhalten |
|---|---|---|---|
| N | bestätigt N | konsistent | weiter |
| N | bestätigt N, angekündigt N+1 | Commit fand nicht statt oder ging unbestätigt verloren; der Aufrufer erhielt nie Erfolg | weiter, Ankündigung wird ersetzt |
| N+1 | bestätigt N, angekündigt dieselbe N+1 | nur die Bestätigung fehlt | Lesen lehnt ab; Schreiben oder `reconcile_witness` bestätigt |
| N+1 | bestätigt N, angekündigt anderes oder nichts | nicht angekündigter Commit | Stopp, Eigentümer |
| < bestätigt | – | Rollback | Stopp, Eigentümer |
| gleiche Revision, anderer Digest | – | Fork | Stopp, Eigentümer |

## 4. Vertrauens- und Ausfalldomäne

- Eigene Administration, eigene Zugangsdaten, eigenes Backup. Kein gemeinsames Restore mit dem Ledger, auch nicht über dasselbe Provider-Konto.
- Der Betreiber des Speichers darf den Witness-Zustand nicht ändern können. In einem Ein-Personen-Projekt ist personelle Unabhängigkeit nicht erreichbar; erreichbar ist technische Trennung. Dieses Restrisiko muss der Eigentümer ausdrücklich entscheiden.
- Freshness-Observer und Witness dürfen keinen Schlüssel teilen. Ob Anchor und Witness denselben Dienst nutzen dürfen, ist Entscheidung 3 im ADR.

## 5. Nachrichten, Schlüssel, Fristen

- Jede Anfrage: Schema-Version, `store_id`, Operation, Werte, frische 256-Bit-Nonce, Schlüssel-ID; signiert mit dem Speicher-Schlüssel (Ed25519, eigene Domain).
- Jede Antwort: dieselbe Nonce, `store_id`, Operation, resultierender Zustand, Ausstellung und Ablauf; signiert mit dem Witness-Schlüssel. Der Speicher prüft Signatur, Bindung und Frist, bevor er den Inhalt auswertet.
- Harte Zeitgrenze je Aufruf, weil die Schreibsperre gehalten wird. Zeitüberschreitung bei `prepare` = kein Commit. Zeitüberschreitung bei `confirm` = unklar, nie Erfolg. Keine automatische Wiederholung mit neuem Inhalt.
- Schlüsselwechsel: neuer Schlüssel wird vom alten und vom Eigentümer bestätigt; Epoche nur steigend; alte Schlüssel bleiben nur zur Prüfung alter Belege. Kompromittierung: Stopp und Eigentümerentscheidung.

## 6. Wiederherstellung und Abnahme

Verlust des Witness: Speicher bleibt gesperrt. Verlust oder Rollback des Speichers: kein automatischer Neubeginn; betroffene Autorisierungen in Quarantäne, neuer Speicher mit neuer `store_id`, neue Generationen, belegte Eigentümerentscheidung.

Vor einer Qualifizierung nötig, jeweils mit eigener Freigabe:
1. getrennte Administration und getrenntes Backup nachgewiesen;
2. atomare, dauerhafte CAS über Prozess- und Host-Grenzen, auch bei Abbruch;
3. Fälschung, Replay, falsche Nonce, falsche `store_id`, abgelaufener Schlüssel abgewiesen;
4. Restore-Übung des Speichers ohne Witness wird erkannt;
5. Ausfall und Zeitüberschreitung in jeder Phase getestet;
6. Belege aufbewahrt und von einer zweiten Implementierung prüfbar.

Der heutige Kandidat enthält nur Vertrag, strenge Formprüfung und ein Test-Double. Signaturen, Nonces und `store_id` sind **nicht** implementiert.

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `PHASE_1=FAIL`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
