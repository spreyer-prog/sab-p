# 20.12.2026 – Native Bestellaggregation: unmittelbarer Persistenznachweis

Ausgang: `a8c9378781293a6ba036014a164fe791029183aa`, Modul 19.0.5.178.218; ausschließlich `agent/leitfaden-gesamtstand`.
Dieses Paket erweitert die tatsächlichen nativen Testpfade, nicht die operativen Geschäftsmodelle. Die Aggregation bleibt fachlich offen.

## Tatsächlich geprüfter Ausgang
- [Schnelltests 50577257887](https://github.com/spreyer-prog/sab-p/actions/runs/50577257887) success: 1851 Python-Tests OK, 21 JavaScript-Tests bestanden. Der neue Test-only-Ausgangscommit löste wegen des Pfadfilters keinen Community-Lauf aus.
- [Community 50572449017](https://github.com/spreyer-prog/sab-p/actions/runs/50572449017) zum vorherigen Commit `6ec1bf03b3c3a4eef55b8209b213829d20df2061`: 430 reguläre native Tests, 0 Fehler/Failures, 8 PostgreSQL-Tests. Beide separaten nativen Aggregationsproben erreichten ihre Lifecycle-Markierungen, scheiterten weiterhin exakt an 7 statt 3 und 2 statt 1 kommerziellen Zeilen. Kein Nachweis für den Ausgangscommit oder einen späteren Commit.
- Quellcode: Bestellerzeugung in `sab_odoo_purchase_bridge_runtime.py` erzeugt pro Bedarf eine Command.create-Zeile. `sab_purchase_material_allocation.py` erzwingt explizit genau eine persistente Zeile; `sab_purchase_line_assignment_guard.py` und `sab_native_purchase_material_validation.py` schützen die 1:1-Identität. `sab_odoo_stock_bridge.py` und `sab_odoo_purchase_project_status.py` übernehmen diese Annahme in Move-Erzeugung und Mengenabgleich. Ein bloßes Zusammenführen von Bestellzeilen wäre deshalb falsch.

## Konkret erweiterte Regression
Die zwei bestehenden nativen Aggregationsproben prüfen zusätzlich die privaten tatsächlichen `sab.purchase.material.allocation`-Zeilen, nach Cacheinvalidierung und unabhängig von berechneten Bedarfsanzeigen:
- exakt sieben einzelne Bedarfsidentitäten für das 4/1/2-Beispiel und zwei für das projektübergreifende 11/4-Beispiel;
- Produkt, Einheit, Rücklink, persistenter Schlüssel und ursprüngliche/aktuelle Allokationsmenge stimmen je Quelle; Summe pro kommerzieller Zeile bleibt korrekt;
- Identität und unveränderte initiale/aktuelle Allokationsmengen werden bei Freigabe, Teil- und Restlieferung, Retoure, Wiederöffnung/Ersatzlieferung und (beim 7→3-Fall) Rechnungserstellung geprüft;
- die bestehende reguläre native Regression zu unterschiedlichen geprüften Preisen prüft nun ebenfalls die getrennten persistenten Zuordnungen.

Der bekannte Zeilenzahlfehler bleibt ausdrücklich der letzte Sollvergleich; die bestehenden Lifecycle-Assertions und die CI-Klassifizierung werden nicht abgeschwächt. Die Prüfungen beziehen sich auf die synthetischen Testfälle mit gleicher Bestell-/Bedarfseinheit. Keine UoM-Verallgemeinerung, kein Beweis für native Parallel- oder Enterprise-Abnahme.

## Lokale Prüfung
6 isolierte Python-Tests mit synthetischen Recordsets bestanden (einschließlich 7→7 und gewünschtem 7→3-Fall, 11/4-Topup, fehlenden/doppelten Quellen, mengenmäßig falscher Allokation bei gleicher Gesamtsumme, falscher Einheit/Produkt/Rücklink, geänderter initialer Menge und ersetzter Persistenz-ID). Syntaxprüfung der zwei neuen lokalen Dateien erfolgreich; Git-Blobs exakt `4264a2146aa4e342c9488ff81a7d3f3e72757af8` und `32132c24b5f822bffb4760bccf7841d416d6bfbd`. Diese Prüfung bestätigt die Assertion, nicht tatsächliche Odoo-Persistenz. Neue native CI und vollständige Syntaxprüfung der geänderten nativen Testdateien müssen separat nachgewiesen werden.

## Grenzen / Übergabe
GitHub-API verfügbar, direkter Git-Checkout und Odoo.sh-DNS gescheitert. Chromium 144 tatsächlich gestartet, Navigation ERR_BLOCKED_BY_ADMINISTRATOR; keine authentifizierte Odoo.sh-Sitzung, keine Build-ID/Logs; keine lokale Odoo/PostgreSQL-Laufzeit. Keine produktive oder historische Änderung, kein Merge/Force-Push. Nächster Funktionsschritt bleibt ein kohärenter Umbau der nativen Bestellung auf persistente Mehrfachallokation, inklusive Bedarfssperren, Ampel, Bestand, Teilwareneingang, Retouren, Ersatzlieferung und Rechnungsabgleich. Keine vollständige Abnahme.
