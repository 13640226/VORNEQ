# WP-01A — Image Worker: sichtbarer Zustand statt `|| sleep infinity`

## Befund (vor dieser Änderung)
- Live-Start-Command (Render, laut Owner-Audit 2026-12-07):
  `DJANGO_SETTINGS_MODULE=config.settings_render python manage.py run_image_jobs --loop --poll-seconds 5 || sleep infinity`
- Auf dem deployten Worker-SHA `f500678` beendet sich der Befehl sofort, wenn das Image-Gate geschlossen ist.
- Auf `main` (`c187f49`) wirft `require_live_release()` **bedingungslos** `IMAGE_WORKER_RELEASE_GOVERNANCE_HOLD`.
- Folge: Der Prozess endet bei jedem Start, `sleep infinity` hält den Service künstlich auf „running“. Der Worker kann nach Code-Lage keine Jobs verarbeiten. (Aus dem Code abgeleitet; Live-Logs noch nicht geprüft.)

## Neuer Vertrag
| Situation | `--loop` | One-shot |
|---|---|---|
| Gate geschlossen / Release-Hold aktiv | bleibt am Leben, `IMAGE_WORKER_IDLE reason=…`, Heartbeat `idle` | Fehler (unverändert) |
| Startup-Preflight fehlgeschlagen | Exit ≠ 0 → Render zeigt Fehler, Neustart | Exit ≠ 0 |
| DB-Fehlerlimit / unerwarteter Fehler | Exit ≠ 0 | Exit ≠ 0 |
| SIGTERM | laufender Poll endet, Heartbeat `stopping` | – |

- Release-Hold ist jetzt per Owner-Schalter aufhebbar: `VORNEQ_AI_IMAGE_WORKER_PROCESSING_ENABLED=true` (Default: aus). Der Schalter ersetzt keine Admission: Preflight-SHA-Bindung, Cutover-Barriere (pro Poll, `IMAGE_WORKER_IDLE reason=CUTOVER_BARRIER`), Gates und Ledger-Prüfung gelten weiter (ADR-021 §4).
- Heartbeat im Cache (`vorneq:image_worker:heartbeat:v1`), max. alle 30 s bzw. bei Zustandswechsel. `STALE` nach 120 s.
- Prüfen: `python manage.py image_worker_status` (Exit 0 nur bei `FRESH`).
  Voraussetzung: Worker und Prüfer nutzen denselben Redis (`REDIS_URL`); ohne Redis meldet der Befehl `MISSING`.

## Ziel-Start-Command (nach Deploy dieses Branches)
```
DJANGO_SETTINGS_MODULE=config.settings_render python manage.py run_image_jobs --loop --poll-seconds 5
```
Reihenfolge: (1) Worker auf diesen SHA deployen, (2) erst dann `|| sleep infinity` entfernen.
Wird nur der Befehl geändert, während der Worker auf `f500678` bleibt, startet er bei geschlossenem Gate in einer Neustart-Schleife.

## render.yaml
Der Worker wird bewusst **nicht** in `render.yaml` ergänzt: Die dortige Web-Definition (`saman-kherad-staging`) entspricht nicht den realen Services (`vorneq-staging`, `VORNEQ`). Ein Blueprint-Sync könnte neue, kostenpflichtige Ressourcen erzeugen. Zuerst `render.yaml` an die realen Services angleichen (eigenes Arbeitspaket).

---
# WP-01B — Chat-Gate und Staging-Budget

- Neuer Opt-in `VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=true`: Ein neuer Deploy sperrt Chat nicht mehr, **sofern** der SHA ein getesteter `main`-Commit ist (CI + Security Audit grün, push auf main). Benötigt `VORNEQ_AI_DEPLOY_READ_TOKEN`. Ohne diese Voraussetzung bleibt Chat gesperrt (fail-closed). Siehe ADR-021 §3.
- Staging-Budget ist jetzt Owner-konfigurierbar. Harte Sicherheitsmaxima:
  - ≤ 1 000 Requests pro Tag
  - ≤ 1 USD Reserve pro Request
  - ≤ 50 USD pro Tag
  - `Cap ≥ Reserve × Requests` (Invariante bleibt)
- Owner-Vorschlag, gültig:
  - `VORNEQ_AI_STAGING_MAX_DAILY_REQUESTS=50`
  - `VORNEQ_AI_STAGING_RESERVE_MICROUSD=100000`
  - `VORNEQ_AI_STAGING_DAILY_CAP_MICROUSD=5000000`
- Validator nur noch an einer Stelle (`staging_policy.budget_config_valid`). Diagnose und Laufzeit können nicht mehr auseinanderlaufen.
