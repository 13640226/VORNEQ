# Lokale Einrichtung

Lokal genügt SQLite. Für die Entwicklung sind kein API-Schlüssel und kein Zugang zu Render nötig.

## Voraussetzungen

- Python 3.11, 3.12 oder 3.14 (diese Versionen prüft die CI)
- Git
- GNU gettext für `compilemessages`

## Installation

```bash
git clone https://github.com/13640226/VORNEQ.git
cd VORNEQ
python -m venv venv
```

Umgebung aktivieren, unter Linux oder macOS:

```bash
source venv/bin/activate
```

Unter Windows (PowerShell):

```powershell
.\venv\Scripts\Activate.ps1
```

Abhängigkeiten installieren:

```bash
python -m pip install -r requirements.txt
```

## Umgebungsvariablen

Das Projekt lädt keine `.env`-Datei. Die Variablen müssen in der Shell gesetzt sein. `.env.example` erklärt sie.

Linux oder macOS:

```bash
export VORNEQ_ENV=development
export DJANGO_SECRET_KEY=nur-lokal
export DJANGO_DEBUG=True
export DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
```

Windows (PowerShell):

```powershell
$env:VORNEQ_ENV = "development"
$env:DJANGO_SECRET_KEY = "nur-lokal"
$env:DJANGO_DEBUG = "True"
$env:DJANGO_ALLOWED_HOSTS = "localhost,127.0.0.1"
```

## Starten

```bash
python manage.py compilemessages
python manage.py migrate
python manage.py runserver
```

Die Website läuft dann unter <http://127.0.0.1:8000/>. Der KI-Chat bleibt ohne eigene Konfiguration ausgeschaltet. Das KI-Budget hat eine eigene Datenbank, die lokal nur für Arbeiten am Ledger gebraucht wird:

```bash
python manage.py migrate --database ai_ledger
```

## Prüfen

```bash
python manage.py collectstatic --noinput
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

Ohne `collectstatic` schlagen Tests fehl, die Seiten mit neuen statischen Dateien aufrufen. Tests für gleichzeitige Zugriffe laufen nur auf PostgreSQL. Maßgeblich ist die CI.

## Betrieb

Staging und Production werden nicht mit dieser Anleitung eingerichtet. Build: `scripts/build_ai_staging.sh` und `scripts/build_ai_production.sh`. Deploy: Workflow `deploy.yml` nach Freigabe des Eigentümers (Issue #448). Stand: [`docs/OPERATIONS_STATE.md`](OPERATIONS_STATE.md).
