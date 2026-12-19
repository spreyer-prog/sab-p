# 17.12.2026 – Wareneingangs-Snapshot: Regressionen der Version 19.0.5.178.170

Basis `115173730bbbe26653817f5efa3c1bf637b9f710`, Branch `agent/leitfaden-gesamtstand`. Modulversion unverändert; ausschließlich Test und Dokumentation.

## Tatsächliche Ausgangs-CI

- [Schnelltests 50165822811](https://github.com/spreyer-prog/sab-p/actions/runs/50165822811): failure, Python-Job 154700627236 meldet 1550 Tests und zehn Failures in test_receipt_allocation_snapshot.SnapshotTest. JavaScript-Job 154700626661 success.
- [Community 50165822756](https://github.com/spreyer-prog/sab-p/actions/runs/50165822756): success, Job 154700625907, 404 reguläre Odoo-Tests ohne Fehler, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsprüfungen erfolgreich. Matrix-GUI einschließlich dauerhafter Lieferantenzuordnung und EK 60/90/80 erfolgreich. Separate native Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.
- Ursache der zehn Schnelltestfehler: alte Store.search-Fixture erwartet die Bedarfs-ID im Suchdomain. Die neue operative Methode sucht bewusst alle Receipt-Ereignisse derselben nativen Bewegung und prüft anschließend die Bedarfsidentität. Die Fixture enthielt auch keinen expliziten Rückverweis auf den Bedarf.

## Korrektur und Nachweis

Vorhandene elf Tests bleiben vollständig erhalten. Die Fixture prüft den neuen Domain und das Limit 2, filtert synthetische Ereignisse nach Bewegung und Eventtyp, enthält den exakten Bedarfsverweis. Sechs zusätzliche Regressionen prüfen fehlendes Ereignis/fehlenden Snapshot bei neuer Buchung, nachgewiesenen Nullanteil, fremden Bedarf auch im historischen Pfad, verdeckte zweite Zuordnung und nicht relevante andere Bewegungen/Ereignisse. Kein operativer Modellcode verändert, keine Tests deaktiviert oder Assertions abgeschwächt.

Lokale Ausführung: Original-Testdatei Blob 7a46da46ec1ed291a905d33839d1a38952aa92a7 mit den aus diesem SHA gelesenen beiden Methodenrümpfen: 11 Tests, 10 Failures. Kandidat: 17/17 bestanden; Python py_compile erfolgreich. Getesteter Kandidaten-Blob e409fd440b0ff903a09f567c002cb041f7a1692f. Kein vollständiger lokaler Odoo-Checkout; Tests sind isoliert, nicht native Integration. Neue Schnelltest-CI separat zu prüfen.

GitHub-API verfügbar. Git-DNS gescheitert; Chromium lokal tatsächlich gestartet und gesteuert, Navigation zum Branch-Einstieg ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID, Installations-/Serverprotokolle, keine lokale Odoo-Laufzeit. Offener PR bleibt unangetastet. Keine Datenänderung, kein Merge/Force-Push.

## Weiter offen

Die operative Bestellaggregation ist nicht Bestandteil dieses Test-Fix. Die Quellcodeprüfung zeigt singuläre Bedarfsreferenzen in sab_odoo_purchase_bridge, sab_odoo_purchase_bridge_runtime, sab_odoo_purchase_project_status und sab_odoo_stock_bridge. Eine zusammengefasste native Bestellposition benötigt persistente mengenbezogene Bedarfszuordnungen und deren Nutzung bei Freigabe, Status, Bestellmengendisposition, Bewegungen, Retouren und Rechnungsabgleich; bestehende singuläre Guards nicht ohne vollständige operative Alternative entfernen. Keine vollständige Abnahme.
