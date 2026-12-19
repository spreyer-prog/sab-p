# Lagerjournal: tatsächlichen Odoo-Fehler bei numerischen Vorgaben beheben – 19.0.5.178.185

18.12.2026. Ausschließlich agent/leitfaden-gesamtstand. Ausgangs-SHA `d004e6d4d49b6720e3adccd022e69af3b8d4127c`. Kein Merge oder Force-Push. Keine zusätzliche Automation.

## Tatsächlich gelesener Ausgangs-CI-Befund

[Schnelltests 50322169917](https://github.com/spreyer-prog/sab-p/actions/runs/50322169917) completed/success.
[Community 50322170134](https://github.com/spreyer-prog/sab-p/actions/runs/50322170134) completed/failure, Job 155227590766: **0 Failures, 1 Error von 415 nativen Tests**. Der Fehler liegt in TestSabStockLedgerBatch.test_invalid_numeric_values_leave_no_journal_or_fence_changes.
Der Stacktrace zeigt den echten Weg durch sab_odoo_stock_bridge.create, sab_stock_movement.create und _sab_prepare_stock_movement_values zu default_get, fields_numeric.Float.convert_to_cache und float_round. Die native Rundung des Kontextdefaults NaN wirft ValueError (cannot convert float NaN to integer), bevor die bisherige EK-Prüfung erreicht wird. Die nachfolgenden obligatorischen ORM-Konkurrenztests und Aggregationsdiagnosen dieses Laufs wurden wegen des roten Installationsschritts nicht erreicht. Frühere Ergebnisse gelten nicht als neue Nachweise.

## Operative Korrektur

Numerische Konvertierungsfehler (TypeError, ValueError, OverflowError) beim Lesen tatsächlich benötigter Vorgabewerte werden am realen SAB-P-Erstellungsweg als fachliche ValidationError gemeldet, innerhalb der vorhandenen Savepoint-Grenze. Sowohl die fehlende Mengen-/Scope-Vorgabe als auch der fehlende Zugangs-EK sind abgesichert. Rechte-, Datenbank- und sonstige Fehler bleiben unangetastet. Gültige Vorgaben, explizite Werte und der automatisch gewichtete EK bei Entnahme bleiben erhalten. Keine Änderung der Buchungshistorie, keine Datenmigration.

Lokaler isolierter Test der exakt abgelesenen und korrigierten Default-Auflösungs-/EK-Fragmente mit rundendem Default-Testdouble: 8 Testmethoden, Ausgang 8 Fehler in Subtests; Kandidat 8/8 erfolgreich. Lokaler Test syntaxgeprüft. Kein vollständiger lokaler Checkout oder Odoo-Laufzeit. Der bestehende native Regressionstest wird nicht abgeschwächt, sondern um ungültige Mengen- und EK-Vorgaben, Sperren-/Journal-Rollback, explizite Werte und gültige Vorgaben erweitert; zusätzlicher isolierter Regressionstest emuliert die zuvor fehlende Konvertierungsgrenze. Vollständige Kandidaten-CI separat nachweisen.

## Konkreter Befund zur weiterhin fehlenden Bestellaggregation

Die tatsächlich gelesene action_create_standard_purchase_orders in addons/sab_project/models/sab_odoo_purchase_bridge_runtime.py (Zeilen 261–379) erzeugt weiterhin je requirement ein Command.create, einschließlich sab_purchase_requirement_id. Die private Persistenz in sab_purchase_material_allocation.py (_assert_allocations, _sab_create_singletons, _sab_sync_singletons, _sab_requirement_for_new_stock_move) setzt weiterhin genau eine Zuordnung je Bestellposition voraus. Die neue Persistenz ist also noch kein freigegebener 1:n-Verbraucher. Nicht durch bloßes Zusammenfassen der line_commands oder Abschwächen der Prüfungen lösen. Für das tatsächliche Aggregationspaket sind die Erzeugungs-, Bedarfsrücklink-, Bewegungs-, Mengen- und Kostenpfade gemeinsam zu ändern und die synthetischen 7→3/2→1-Tests als verbindlicher Funktionsnachweis auszuführen. Die bisherige Freigabe und persistente Zuordnung dürfen nicht umgangen werden. Revisionsübergreifende Nachtragsabrechnung weiterhin offen.

## Umgebung und Grenzen

GitHub-API und Live-HEAD funktionsfähig. Direkter Git-Zugang/DNS und Odoo.sh-DNS fehlgeschlagen; Chromium 144.0.7559.96 tatsächlich gestartet, Navigation zum vorgegebenen Entwicklungsbranch ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder gelesenen Enterprise-Logs; keine lokale Odoo-/PostgreSQL-Laufzeit. Bestehender PR nicht verändert. Keine Produktivdaten und keine historische Buchungsänderung. Keine vollständige Abnahme.
