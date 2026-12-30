# MAE-WF-01 / MAE-WF-02: Event-Datei, veralteter Erfolg und Bootstrap

Stand: 2026-12-30, Basis `main` `18396712612125750e436d75ae284afdde07f203`.
Dieses Dokument erteilt keine Freigabe und ändert kein Ruleset.

## MAE-WF-01: Ursache

Der erste Schritt beider Jobs las `EVENT_PATH: ${{ github.event_path }}`.
Der Runner wertet den `env`-Block eines Schritts aus
(`StepsRunner.cs`, Zeile 124), bevor er die Event-Datei schreibt und
`event_path` setzt (`ActionRunner.cs`, Zeile 141; geprüft an `actions/runner`
v2.338.2, der Version aus dem Fehlerlog). Im ersten Schritt eines Jobs ist der
Ausdruck deshalb leer. Die vom Runner gesetzte Variable `GITHUB_EVENT_PATH`
entsteht erst danach und ist gefüllt.

Belegte Fehlläufe, alle mit `FileNotFoundError` und leerem `EVENT_PATH`:
52712847339 (#950), 52712834456 (#948), 52712833615 (#944), 52712840637 (#949).
Der Fehler hängt nicht am Entwurfsstatus.

Der Fehler kam mit PR #943 (Commit `427b4c02`) auf `main`. PR #943 selbst wurde
noch vom vorherigen Workflow auf `66ab3b9a` bewertet; deshalb war sein Status
grün. Die vorhandenen Tests prüften nur den Text des Workflows.

Korrektur: Beide Jobs lesen `GITHUB_EVENT_PATH` und lehnen einen fehlenden Pfad,
eine fehlende Datei, ungültiges JSON und Nicht-Objekte mit eigener Meldung ab.
Es gibt keinen Ersatzpfad. Alle Prüfungen von Repository, PR, Head, Base und
Workflow-Herkunft sind unverändert.

## MAE-WF-02: veralteter Erfolg

Bricht ein Lauf vor dem Evaluator ab, veröffentlicht er keinen Commit-Status.
Ein früheres `success` auf demselben Head bliebe gültig, auch nach einem
Widerruf durch den Eigentümer. Am 2026-12-30 trug kein offener PR ein solches
`success`.

Korrektur: Ein letzter Schritt läuft bei Fehler oder Abbruch und schreibt
`failure`, sofern der neueste Status nicht schon `failure` ist. Er kann keinen
anderen Zustand schreiben.

Restrisiko, nicht behoben: Startet der Lauf gar nicht oder lehnt die API den
Schreibzugriff ab, bleibt der alte Status bestehen. Der Job schlägt dann mit
`M03_FAILURE_STATUS_UNCONFIRMED` fehl. M-03 bleibt offen.

## Bootstrap

`pull_request_target`, `issue_comment` und `merge_group` führen die
Workflow-Datei von `main` aus. Diese ist defekt, also kann sie den Pflichtstatus
`merge-authorization` für keinen PR setzen, auch nicht für diese Korrektur.
Das Ruleset 28308775 verlangt den Status und kennt keine Ausnahme. Der normale
Weg ist damit geschlossen.

Nicht zulässig sind ein selbst gesetzter Status, ein gleichnamiger Job auf dem
PR-Zweig, ein direkter Push auf `main` und ein dauerhaft gelockertes Ruleset.

| Weg | Wirkung | Bewertung |
| --- | --- | --- |
| A: Eigentümer entfernt nur `merge-authorization` für einen einzigen Merge und stellt es sofort wieder her | Die übrigen 12 Pflichtprüfungen gelten weiter | kleinster Eingriff |
| B: Eigentümer trägt sich befristet als Ausnahme ein | Alle Prüfungen sind umgehbar | größer als nötig |
| C: Warten | Kein PR kann gemergt werden | sicher, löst nichts |

Weg A braucht eine eigene, ausdrückliche Entscheidung des Eigentümers mit
exaktem Head und exakter Base. Bedingungen:

1. Alle übrigen 12 Pflichtprüfungen und der Security Audit sind für den exakten Head grün.
2. Das Ruleset wird vorher vollständig gesichert.
3. Kein anderer PR wird im Zeitfenster gemergt.
4. Direkt danach wird das Ruleset wiederhergestellt und Feld für Feld verglichen.
5. Danach folgt ein Nachweis auf `main`: ein Entwurfs-PR endet mit `failure`
   „draft PR is not merge-ready“, ein bereiter PR ohne Freigabe mit „no valid
   owner authorization“.

Bis Schritt 5 belegt ist, gilt die Merge-Autorisierung als nicht qualifiziert.
