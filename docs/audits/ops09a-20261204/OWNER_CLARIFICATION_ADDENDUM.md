# OPS-09A / OPS-09B — Nachtrag zur Einordnung der Deployments

**Datum:** 2026-12-04  
**Status:** Nachtrag; keine Release-, Merge- oder Schließungsfreigabe.  
**Historische Evidenz:** unverändert. SHA256SUMS.txt des ursprünglichen Pakets gilt weiterhin ausschließlich für die dort aufgeführten 67 Dateien.

## Eigentümererklärung

Der Eigentümer erklärte im Gespräch am 2026-12-04, dass Deployments absichtlich manuell ausgeführt wurden. Diese Erklärung ist als Eigentümeraussage zu dokumentieren, nicht als unabhängige technische Identifikation eines Akteurs für jeden einzelnen historischen Deployment-Datensatz.

Absichtliche manuelle Deployments sind nicht allein wegen einer Abweichung vom GitHub-Workflow als Angriff, Kompromittierung oder Handlung eines Dritten einzustufen. Die Übereinstimmung mit den zum jeweiligen Zeitpunkt geltenden Freigabe- und Verfahrensregeln ist getrennt zu bewerten. Eine spätere Erklärung ersetzt nicht automatisch eine zum Ereigniszeitpunkt erforderliche dokumentierte Freigabe.

## Ergänzende Render-Auswertung (nur lesend)

Zeitraum: 2026-11-05 UTC bis 2026-12-04. Die vorhandenen Deployment-Datensätze der beiden Webdienste wurden über die Render-Schnittstelle seitenweise gelesen.

| Trigger | Staging | Production | Gesamt |
|---|---:|---:|---:|
| api | 101 | 63 | 164 |
| manual | 42 | 57 | 99 |
| deploy_hook | 67 | 41 | 108 |
| service_updated | 72 | 51 | 123 |
| Gesamt | 282 | 212 | 494 |

Die Tabelle umfasst alle erfassten Deploy-Versuche, nicht nur erfolgreiche oder unautorisierte Deployments.

Von 62 historischen Drift-Episoden aus OPS-09A konnten 60 anhand von Umgebung, vollständigem SHA und zeitlichem Intervall einem Render-Datensatz zugeordnet werden: api 33, manual 17, service_updated 10. Bei zwei Beobachtungen fehlte eine verwendbare Release-Identität. Die Zuordnung nutzt die erste Beobachtung der jeweiligen Episode sowie den Abschlusszeitpunkt und das dokumentierte Aktualisierungsintervall des Deployment-Datensatzes. Sie ist keine unabhängige Attestierung des Live-Zustands oder des ausführenden Akteurs.

Die Render-Antworten enthalten keinen nachgewiesenen Akteur oder API-Key-Identifier. Die Eigentümererklärung wird daher nicht pauschal auf api-, deploy_hook- oder service_updated-Ereignisse übertragen. Auch service_updated belegt nicht, welche Einstellung von wem verändert wurde.

Vier zuvor gemeldete Überwachungslücken wurden in der Render-Historie bestätigt: Staging 54f57fd, cae624f, 1543e00; Production f65ccdb. Die Einstufung der Freigaben ist gesondert vorzunehmen.

## Aktueller dokumentierter Stand

Die letzten als live geführten Deployment-Datensätze beider Webdienste vom 2026-11-30 weisen den vollständigen SHA 9f2ab8a14b00fe7138fa5815b10e87cfe75ba655 auf. Dieser SHA stimmt mit den dokumentierten SEC03-Freigaben in #448 überein. Der Trigger beider letzten Datensätze ist service_updated. Ein neuer HTTP-Health-Check war nicht Bestandteil dieser ergänzenden Auswertung.

## Folgerungen

- Historische Drift-Beobachtungen und die ursprünglichen Analysedateien bleiben unverändert erhalten.
- Absicht, Trigger, Verfahrenskonformität, Freigabe und unabhängige Akteuridentität sind getrennt zu erfassen.
- Deploy Watch muss auch kurzlebige, zwischen zwei Health-Abfragen erfolgte Deployments erkennen; eine dauerhafte Historienabstimmung ist erforderlich.
- Eine manuelle Veröffentlichung durch den Eigentümer bleibt nach den einschlägigen Regeln in #448 zu beurteilen. Dieser Nachtrag ändert diese Regeln nicht.
- Die technische Ursache der zwei Beobachtungen ohne Release-Identität sowie die Akteuridentität der historischen Deployments bleiben unabhängig unverifiziert.
- #544 und #448 bleiben offen. LIVE_RELEASE_HOLD bleibt unverändert.
- Keine Render-Konfiguration, keine Secrets, keine Deployments oder Migrationen wurden für diesen Nachtrag geändert.

**Verdict:** OWNER_STATEMENT_RECORDED / HISTORICAL_TRIGGER_CORRELATION_60_OF_62 / ACTOR_NOT_INDEPENDENTLY_VERIFIED / RELEASE_HOLD_UNCHANGED.
