# CHAT-UI-03 – Chat auf dem Telefon

## Anlass

Auf dem Telefon blieben für die Antwort etwa zwei Zeilen. Kopfbereich, Eingabe, Hinweise und die untere
Navigation belegten den Rest. Gemessen bei 360 × 667 px: 195 px für das Gespräch.

## Änderung (nur bis 719 px Breite)

- Eine Werkzeugzeile: Gespräche, Titel, Menü, Info. Gespräche und Info öffnen sich als Ebene über dem Chat.
- Eine Eingabezeile: Text, Mikrofon, Senden. Sie wächst mit dem Text.
- Die untere Navigation entfällt im Chat. Dieselben Ziele stehen im Menü oben, auch das Bildstudio.
- Der vollständige Hinweis steht vor der ersten Frage und unter „Info“, während des Gesprächs eine Kurzfassung.
- „Chat löschen“ entfällt neben der Eingabe; „Neues Gespräch“ steht unter „Gespräche“.
- Mit geöffneter Bildschirmtastatur bleibt die Eingabe sichtbar (`interactive-widget=resizes-content`).
  Nach einer Antwort öffnet sich die Tastatur nicht von selbst.

Ergebnis bei 360 × 667 px: mehr als 450 px für das Gespräch. Tablet und Desktop sind unverändert.
