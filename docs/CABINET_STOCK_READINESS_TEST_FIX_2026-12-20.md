# 20.12.2026 – Schnelltestreparatur Fertigproduktbestand (Modul 19.0.5.178.218)

Ausgang `6ec1bf03b3c3a4eef55b8209b213829d20df2061`, ausschließlich `agent/leitfaden-gesamtstand`.
Kein produktiver Modellcode und keine Modulversion geändert.

## Tatsächlicher Befund
[Schnelltests 50572449016](https://github.com/spreyer-prog/sab-p/actions/runs/50572449016): failure, 1851 Python-Tests, ein Error: NameError _cabinet_quant_eligibility in test_cabinet_stock_readiness.test_aggregate_and_missing. JS-Job success.
[Community 50572449017](https://github.com/spreyer-prog/sab-p/actions/runs/50572449017): success; Log 430 reguläre native Tests ohne Failures/Errors, 8 PostgreSQL-Tests, vier reale parallele ORM-Szenarien, zwei Mindestbestandsproben ohne Fehler. Matrix-GUI mit Technikfreigabe, Einkauf, Lieferantenzuordnung, Austausch, Entfernung und direkter Mengenänderung erfolgreich. Separate native Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1; kein Abnahmenachweis für die Aggregation.

## Korrektur
Der AST-basierte isolierte Test lädt den tatsächlichen neuen Eignungshelfer zusammen mit dem bestehenden Methodenkörper. Zusätzliche Assertions für Firmenlagerort, interne Nutzung, keine Charge und kein Paket. Keine Abschwächung/Deaktivierung bisheriger Tests; keine Änderung der Reservierungslogik.
Lokaler isolierter Test mit aus dem SHA gelesenen und rekonstruierten Methodenkörpern: Ausgang 1 Error von 5, Kandidat 5/5 PASS; py_compile PASS. Ausgangs-Testblob 7e93ac88cff830c5f93278abd81bd18cd3cb584b, lokal getesteter Kandidatenblob 2da670f7b98bf9e654fdeb80e03367a01e3732fe. Neue vollständige CI noch nicht nachgewiesen.

## Grenzen und Übergabe
GitHub-API verfügbar; direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144 gestartet, tatsächliche Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log; GitHub-Commitstatus pending ohne Status-Einträge. Kein vollständiger lokaler Odoo-/PostgreSQL-Test. Keine historischen/produktiven Daten, kein Merge/Force-Push.
Nächster Funktionsschritt bleibt der gemeinsame Umbau der nativen Bestellerzeugung, persistenten Mehrfachallokation, Bedarfs-/Projektstatusberechnung und Lagerbewegungszuordnung mit Teilwareneingang und Retouren. Revisionsübergreifende Fakturierung und Enterprise-Abnahme offen.
