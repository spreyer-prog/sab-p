# 16.12.2026 – NTG: physische Herkunft und kalkulierter EK vor kaufmännischer Entscheidung (19.0.5.178.148)

Ausgangscommit `455231064e59f9eba8adc61188344992bee2d5b6`, ausschließlich agent/leitfaden-gesamtstand.

## Ausgangsnachweis

GitHub Schnelltests [49876763600](https://github.com/spreyer-prog/sab-p/actions/runs/49876763600) und Community [49876763570](https://github.com/spreyer-prog/sab-p/actions/runs/49876763570) completed/success. Gelesene Joblogs: 1430 isolierte Python-Tests ohne Fehler oder Skip, JS success; 388 native Odoo-Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsbefunde weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine fachliche Gesamtfreigabe. Der konkrete Branch-HEAD und offene PR #1 wurden geprüft, PR bleibt unverändert.

## Tatsächliche Korrektur

Die Kundenbeauftragungsentscheidung und der aktuelle dokumentierte Nachtragsstatus nutzen nun dieselbe bereits vorhandene physische Scope-Prüfung wie die Nichtabrechnungsentscheidung. Zuvor konnten zwei aktive Paketzeilen mit derselben physischen Schrankposition, eine einseitig als entfernt markierte Paketzeile bei weiterhin aktivem Schrankmaterial oder ein falscher Stücklistentyp den dokumentierten Zusatzwert unbeanstandet lassen. Außerdem wird die Übereinstimmung des kalkulierten Material-EK mit dem Komponenten-EK und die Abwesenheit ungeklärter Hilfsmaterialkosten nun auch bei genau einer Materialkomponente geprüft (vorher nur mehrere Komponenten). Nicht endliche Kosten werden abgewiesen. Vor neuer Entscheidung erfolgt die Scope-Prüfung unter den vorhandenen Transaktionssperren, bei Wiederholung und in der Übersicht erneut. Bestehende Beauftragungsnachweise und Snapshots werden nicht umgeschrieben; bei Abweichung wird der aktuelle Status als stale ausgewiesen und der dokumentierte Betrag aus der aktuellen Summe ausgeschlossen. Der genaue frühere Snapshot-Aufbau bleibt erhalten.

## Tests und Grenzen

Acht lokale isolierte Tests mit rekonstruierten tatsächlichen Helper-Rümpfen und synthetischen Datensätzen: Ausgang sechs reproduzierte Fehler, Kandidat 8/8 erfolgreich; Python-Syntax der lokalen Methodenausschnitte und des Harness erfolgreich. Bestehende Repository-Regressionen für Approval/Overview erweitert. Echte Odoo-E2E-Regressionsmethode für vorübergehende synthetische Typ-/EK-Inkonsistenz vor und nach Dokumentation ergänzt, mit Savepoint-Rollback; Kandidaten-CI noch nicht bestätigt. Kein vollständiger Checkout oder Odoo-Laufzeit. Direkter Git-DNS und Odoo.sh-DNS fehlgeschlagen; Chromium 144.0.7559.96 startete tatsächlich, Navigation zum Entwicklungsbranch ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log, GitHub-Commitstatus leer. Keine Änderung historischer/produktiver Belege oder Vertragswerte, kein Merge/Force-Push.

Keine Aktivierung der revisionsübergreifenden Abrechnung und keine native Bestellaggregation in diesem Paket. Die bestehende operative Schlussrechnungssperre bleibt erhalten. Kernschritt bleibt der zusammenhängende Umbau der singulären Bestell-/Bedarfszuordnung auf persistente Mengenallokationen, einschließlich Lagerbewegungen und Retouren; kein bloßes Zusammenführen von Lieferantenbelegen.
