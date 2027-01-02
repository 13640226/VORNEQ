# A04: Grenze zwischen letzter Prüfung und Versand (offline) — V1

```
STATUS = PROPOSED / DESIGN_ONLY
A04 = OPEN
RUNTIME_EGRESS_CONTROL = NOT_QUALIFIED
DATE = 2026-12-31
```

Dieses Dokument beschreibt die Grenze. Es löst den Befund nicht und erteilt keine Freigabe.

## Befund

Ein Widerruf, der nach der letzten Prüfung und vor dem Aufruf des Providers wirksam wird, verhindert den Versand nicht. Nachweis: `test_open_revocation_after_final_check_should_block_send` in `config/test_deployment_findings_offline.py`. Der Test ist als erwarteter Fehler markiert und bleibt es, bis die Eigenschaft wirklich gilt.

Eine weitere lokale Prüfung verkleinert das Zeitfenster, schließt es aber nicht. Datenbank und externer Aufruf haben keine gemeinsame Transaktion.

## Grenzen im Prototyp

| Grenze | Ort in `DurableJournal.dispatch` | Was gilt |
|---|---|---|
| Entscheidung | Transaktion, die `DISPATCHING` schreibt | Freigabe, Frist, Widerruf und Gate werden gemeinsam geprüft |
| Beobachtung des Widerrufs | jede Transaktion, die `revoked` liest | nur vorher festgeschriebene Widerrufe sind sichtbar |
| Letzte Prüfung | Transaktion nach der Bestätigung des Witness | ein Widerruf bis hier führt zu `SUPPRESSED_BEFORE_SEND` |
| Seiteneffekt | `provider.submit` | ab hier nicht mehr lokal rücknehmbar |
| **Offenes Fenster** | zwischen letzter Prüfung und Seiteneffekt | **ein Widerruf wirkt nicht** |

## Erwartetes Verhalten bei gleichzeitigem Widerruf

| Zeitpunkt des Widerrufs | Ergebnis |
|---|---|
| vor der Entscheidung | verweigert, kein Versand |
| zwischen Marker und letzter Prüfung | `SUPPRESSED_BEFORE_SEND`, kein Versand |
| im offenen Fenster | Versand möglich, genau einmal, aufgezeichnet, nie wiederholt |
| nach dem Versand | kein Rückruf; nur lesende Abstimmung |

Ein unklarer Ausgang bleibt `UNKNOWN`. Er wird nie als Erfolg oder sicherer Fehlschlag gemeldet und nie erneut gesendet.

## Was für eine Schließung nötig wäre

1. **Prüfung an der Schreibgrenze.** Der Provider oder ein getrenntes Gateway, das allein die Zugangsdaten hält, weist eine veraltete Generation oder einen widerrufenen Grant selbst ab. Ohne diese Fähigkeit gibt es lokal keine Sicherheit (R5.1, Abschnitt 7).
2. **Generation-Fencing.** Jeder Aufruf trägt eine monoton steigende Generation. Nach einem Widerruf wird sie erhöht, die Schreibgrenze lehnt kleinere Werte ab.
3. **Vertrauenswürdige Zeit.** Keine vom Aufrufer gelieferte Zeit. Fehlende, unsichere, rückläufige oder zu stark abweichende Zeit führt zur Verweigerung.
4. **Gemessene Schranke.** Größte Zeit vom Widerruf bis zur wirksamen Abweisung, gemessen und vom Eigentümer genehmigt.

Offen ist, ob Render eine solche Abweisung unterstützt. Das wurde nicht geprüft.

## Testentwurf, synthetisch

Nicht umgesetzt. Alle Fälle brauchen ein nachgebildetes Gateway, das `FakeProvider` allein aufrufen darf.

| ID | Fall | Erwartet |
|---|---|---|
| A04-T01 | Widerruf im offenen Fenster, Gateway prüft den Grant selbst | kein Versand |
| A04-T02 | Aufruf mit alter Generation nach Erhöhung | abgewiesen |
| A04-T03 | zwei Ausführer, gleiche Generation | höchstens ein Versand |
| A04-T04 | Gateway kann den Stand des Widerrufs nicht lesen | abgewiesen |
| A04-T05 | Uhr fehlt, läuft rückwärts oder weicht zu stark ab | abgewiesen |
| A04-T06 | Antwort geht nach dem Versand verloren | `UNKNOWN`, kein zweiter Versand |
| A04-T07 | Aufruf am Gateway vorbei | technisch unmöglich, nicht nur verboten |

A04 darf erst als gelöst gelten, wenn A04-T01 bis A04-T07 bestehen **und** die Abweisung an der echten Schreibgrenze getrennt nachgewiesen ist. Synthetische Tests allein genügen nicht.
