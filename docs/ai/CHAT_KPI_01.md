# CHAT-KPI-01 – Chat-Qualität in drei Zahlen

```
python manage.py ai_chat_kpi            # letzte 30 Tage
python manage.py ai_chat_kpi --days 7
```

| Zahl | Bedeutung |
| --- | --- |
| `SUCCESS_RATE` | fertige Antworten geteilt durch alle Fragen, die beantwortet werden sollten |
| `WAIT_P95` | 95 % der fertigen Antworten waren nach dieser Zeit vollständig gespeichert |
| `COST_PER_ANSWER` | abgerechnete Kosten im Ledger je fertiger Antwort, einschließlich bezahlter Fehlversuche |

Nicht als Fehler zählen Fragen, die vor dem Modell abgelehnt (Limit, nicht unterstützt, zu lang) oder vom Nutzer
gestoppt wurden; sie stehen in `REFUSED_OR_STOPPED`. Unsichere Buchungen stehen getrennt in `UNCERTAIN_TOTAL`.
Endgültig gelöschte Gespräche fehlen in allen Zahlen. Fehlende Daten heißen `UNKNOWN`, nie 0. Unter 50 Fragen sind
die Werte nur ein erster Eindruck.

Der Befehl liest nur vorhandene Daten: keine Migration, kein Modellaufruf, keine Inhalte, Titel oder Nutzer-IDs in der Ausgabe.
