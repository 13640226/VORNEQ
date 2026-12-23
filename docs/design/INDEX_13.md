# INDEX-13 – Startseite

Aufbauend auf `index-workspace-v10.css`; das neue Layout liegt in `assets/css/index-13.css` (nur `.vq-ix13`).

## Leitidee

VORNEQ zeigt, woher eine Antwort kommt. Eine Regel gilt auf der ganzen Seite: **durchgezogene Linie** = Quelle
vorhanden bzw. Anwendung offen, **gestrichelte Linie** = keine Quelle bzw. noch nicht offen. Der Zustand steht
bei nicht offenen Anwendungen zusätzlich als Text; bei offenen bleibt er für Screenreader erhalten.

## Verhalten

- Gäste: Überschrift, Suche, beschriftetes statisches Antwortbeispiel, Anwendungen, Anmeldung. Weiterhin null
  Datenbankabfragen und keine KI-Prüfung.
- Angemeldete: Suche, dann eigene Arbeit und Schnellaktionen, dann Anwendungen (vorher umgekehrt).
- Das zitierte Beispiel ist die echte Definition „Provenienz“ der verlinkten Seite (gleiche msgid, Test vorhanden).
- Das Suchfeld ruft nie ein Modell auf. Enter sucht, Umschalt+Enter fügt eine Zeile ein, Strg+Enter bleibt gültig.
- KI-Chat bleibt ein eigener Link hinter der Server-Freigabe. Ohne Zugang steht dort, dass ein freigegebenes Konto
  nötig ist; „demnächst“ entfällt, weil der Chat für freigegebene Konten läuft.
- `canonical`, `hreflang` und `og:url` sind absolute Adressen.
