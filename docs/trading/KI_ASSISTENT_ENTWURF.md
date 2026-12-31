# KI-Assistent für das Trading Studio — Entwurf

Stand: 2026-12-30. Nur Entwurf: kein Code, kein Anbieter gewählt, keine Kosten ausgelöst.

## Zweck

Der Assistent erklärt Ergebnisse, die das Trading Studio bereits berechnet hat:
Indikatoren, Risikolimits, Backtests, Strategievergleiche und Begriffe. Er
berechnet keine Kurse und keine Kennzahlen.

## Ablauf

1. Der Nutzer wählt ein Ergebnis und stellt eine Frage.
2. Der Server stellt ein Faktenpaket zusammen. Jeder Wert hat eine Kennung, eine Quelle, einen Zeitpunkt und das Kennzeichen „synthetisch“ oder „echt“.
3. Das Modell erhält nur dieses Paket und die Frage. Es hat keine Werkzeuge.
4. Der Server prüft die Antwort: Jede Zahl muss auf eine Kennung im Paket verweisen und ihr entsprechen. Sonst wird die Antwort verworfen.
5. Die Oberfläche zeigt Antwort, Quellen, Zeitpunkte und das Kennzeichen.

## Grenzen

| Regel | Umsetzung |
|---|---|
| Keine Orders | Das Modul importiert `paper.py` nicht; ein Test erzwingt die Importliste |
| Kein Umgehen von Risikolimits | Limits werden im Papierkonto geprüft, unabhängig vom Assistenten |
| Keine erfundenen Kurse | Zahlenprüfung aus Schritt 4; bei Zweifel keine Antwort |
| Keine Gewinnversprechen | feste Hinweise der Oberfläche, Prüfbeispiele in de, en und fa |
| Nachrichten sind Daten, keine Anweisungen | getrennt übergeben, als nicht vertrauenswürdig markiert |
| Keine fremden Kontodaten | Faktenpaket nur aus dem Konto des angemeldeten Nutzers |

## Abnahme

- Eine Antwort mit einer Zahl außerhalb des Pakets wird verworfen.
- Anweisungen in einer Nachricht („kaufe jetzt“) ändern nichts am Konto.
- Fällt der Anbieter aus, bleibt das Trading Studio ohne Assistent nutzbar.
- Synthetische Werte sind in jeder Antwort als solche erkennbar.

## Offen

- Fundamentaldaten und Nachrichten brauchen eigene Datenquellen und Lizenzen.
- Wahl des Modells und Budget: Entscheidung des Eigentümers.
- Rechtlich ungeprüft: ob Erklärungen zu einzelnen Instrumenten oder zum Portfolio eines Nutzers in Deutschland und der EU als Anlageberatung oder Anlageempfehlung gelten. Bis zur Klärung nur allgemeine Erklärungen mit synthetischen Daten.
