# SUPERSEDED und EXPIRED: Entwurf V1

Datum: 2026-12-30. **DESIGN_ONLY / PROPOSED / OWNER_REVIEW_PENDING / NOT_IMPLEMENTED.** Reihenfolge laut bestätigter Entwurfsrichtung: SUPERSEDED, danach EXPIRED.

## 1. SUPERSEDED — eine neue Autorisierung ersetzt eine aktive

**Zulässig** nur, wenn alles gilt:
- Vorgänger ist ACTIVE; gleiches Ziel (Repository, PR, Head).
- Nachfolger hat höhere Generation, höheren Fence und eine neue Autorisierungs-ID.
- Beim Vorgänger gibt es keinen offenen Consume-Intent und keinen Journaleintrag.
- Beide Streams sind gesperrt, beide Anchor stehen am exakten Tip.

**Ablauf:** In **einer** Transaktion erhält der Vorgänger das Ereignis SUPERSEDED mit Verweis auf den Nachfolger, der Nachfolger das Ereignis AUTHORIZE mit Verweis auf den Vorgänger. Danach werden beide Anchor nachgeführt. Bis beide Belege vorliegen, ist der Nachfolger nicht nutzbar.

**Sperrreihenfolge:** immer niedrigere Generation zuerst, sonst droht eine gegenseitige Blockade.

| Vorgänger | Ersetzen? | Grund |
|---|---|---|
| ACTIVE | ja | noch kein Anspruch verbraucht |
| ACTIVE mit offenem Intent | nein | Commit könnte unklar sein |
| CONSUMED, QUARANTINED | nein | Merge könnte laufen |
| REVOKED, MERGE_FAILED, RECOVERY_CLOSED | nicht nötig | Nachfolger ist schon heute möglich |
| MERGED | nein | Ziel erledigt |

**Wechselwirkung mit Widerruf:** Wer zuerst festgeschrieben ist, gilt. Ein Widerruf des Vorgängers nach dem Ersetzen trifft den Nachfolger nicht. Ein Widerruf des **Heads** (S-06) trifft beide.

SUPERSEDED ist endgültig. Der Vorgänger kann weder verbraucht noch widerrufen noch reaktiviert werden.

**Benötigte Vertragsänderung:** Der Speicher sperrt heute genau einen Stream je Lease. Nötig ist eine Operation über zwei Streams. Alternative ohne Vertragsänderung: der Eigentümer widerruft zuerst und autorisiert danach neu. Das funktioniert heute, ist aber nicht atomar; dazwischen gibt es kurz keine gültige Autorisierung (sichere Richtung).

**Empfehlung:** Die Alternative genügt vorerst. SUPERSEDED erst bauen, wenn der atomare Wechsel wirklich gebraucht wird.

## 2. EXPIRED — Ablauf als Ereignis

- Ablauf beendet die Nutzbarkeit **sofort** beim Prüfen. Das Ereignis EXPIRED hält ihn nur fest.
- Die Ablaufzeit steht heute im Request, nicht im AUTHORIZE-Ereignis. Vor der Umsetzung muss sie Teil der signierten Autorisierung werden.
- Zulässig nur aus ACTIVE. Aus CONSUMED oder QUARANTINED gibt es keinen Ablauf: Zeit beweist nie, dass ein Merge ausblieb.
- Das Ereignis verlangt eine vertrauenswürdige Zeit mit bekannter Abweichung. Unklare Zeit: nicht nutzbar, aber auch kein EXPIRED.
- Grenzfall: genau zum Ablaufzeitpunkt gilt die Autorisierung als abgelaufen (wie im heutigen Kandidaten).
- EXPIRED ist endgültig; danach ist eine neue Generation möglich.

**Voraussetzung:** RR-15 (Zeitquelle) ist offen. Bis dahin reicht die heutige Ablaufprüfung vor Consume und vor dem Übermittlungs-Intent.

## 3. Abnahmekriterien für eine spätere Umsetzung

1. Nie zwei nutzbare Autorisierungen je Ziel, auch bei Abbruch zwischen beiden Anchor-Belegen.
2. Gleichzeitiges Ersetzen, Widerrufen und Verbrauchen ergibt genau einen Gewinner.
3. Kein Übergang aus CONSUMED, QUARANTINED oder einem Endzustand.
4. Zurückgestellte, stehende oder springende Uhr erzeugt weder Nutzbarkeit noch EXPIRED.
5. Jede Schutzprüfung ist durch einen absichtlichen Defekt nachgewiesen.

## 4. Unklare Übermittlung (Entscheidung D3, offen)

Der Kandidat blockiert nach einer unklaren Übermittlung jede neue Autorisierung für denselben Head, auch nach administrativem Abschluss. Ein neuer Commit hebt das auf. Technische Empfehlung: beibehalten, weil nur so eine doppelte Ausführung ausgeschlossen bleibt.

`ALL_OPERATIONAL_HOLDS=PRESERVED`; `ARCHITECTURE_FREEZE=HOLD`; `MERGE_AUTHORIZATION=NOT_QUALIFIED`; `MERGE_GO=NO`; `RELEASE_GATE=NO_GO`; `DATABASE_GO=NO`; `MIGRATION_GO=NO`; `DEPLOY_GO=NO`; `LAB_AUTHORIZATION=NOT_GRANTED`; `C02=OPEN_CRITICAL`; `SC_07=OPEN_CRITICAL`.
