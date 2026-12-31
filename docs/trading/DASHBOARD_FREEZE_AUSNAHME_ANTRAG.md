# Antrag: begrenzte Ausnahme vom Architecture Freeze — Trading Dashboard

Stand: 2026-12-30. Status: **PENDING**. Ohne Entscheidung wird nichts eingebunden.
Entwurf und Abnahmekriterien: `docs/trading/TRADING_DASHBOARD_V1_ENTWURF.md` (seit #949 auf `main`).

```
SCOPE = TRADING_DASHBOARD_ONLY
DATA = SYNTHETIC_ONLY
PERSISTENCE = DISABLED
BROKER_CONNECTION = DISABLED
REAL_MONEY = DISABLED
STAGING = DISABLED
PRODUCTION = DISABLED
```

## Genauer Umfang

| Datei | Änderung |
|---|---|
| `apps/trading_studio/apps.py` | neu: Django-App ohne Modelle |
| `apps/trading_studio/gate.py` | neu: Schalter, Umgebung und Benutzerkonto; sonst 404 |
| `apps/trading_studio/forms.py`, `views.py`, `urls.py`, `chart.py` | neu: Eingaben, eine Ansicht, Diagramm als SVG |
| `apps/trading_studio/templates/trading_studio/dashboard.html` | neu |
| `apps/trading_studio/static/trading_studio/dashboard.css` | neu |
| `apps/trading_studio/backtest.py` | `Report` um die Liste der Trades ergänzen |
| `config/settings.py` | eine Zeile in `INSTALLED_APPS`, ein Schalter mit Standard aus |
| `config/urls.py` | eine Route `trading/`, nur wenn der Schalter in der Entwicklungsumgebung an ist |
| `apps/core/environment_parity.py` | Eintrag für den Schalter |
| `locale/de`, `locale/fa` | Übersetzungen; Englisch steht im Code |

Nicht im Umfang: Startseite, Navigation, Registrierung in `platform_shell`,
Migrationen, neue Pakete, Netzwerkzugriff, Speicherung, Papierorders von Hand.

## Prüfung, Rückweg, Ende

- Tests: alle zehn Abnahmekriterien des Entwurfs; zusätzlich ein Test, dass die Route in Staging und Production nicht existiert, auch wenn der Schalter gesetzt ist, und dass die App keine Migration enthält.
- Rückweg: Commit zurücknehmen. Es gibt keine Daten und keine Migration.
- Ende: mit der Abnahme von V1, spätestens am 2027-02-28. Danach gilt der Freeze wieder.

## Freigabetext

```
OWNER-DECISION TRADING-DASHBOARD-FREEZE-EXCEPTION-01
SCOPE = docs/trading/DASHBOARD_FREEZE_AUSNAHME_ANTRAG.md
EXPIRES = 2027-02-28
MERGE_GO = NO, DEPLOY_GO = NO
```
