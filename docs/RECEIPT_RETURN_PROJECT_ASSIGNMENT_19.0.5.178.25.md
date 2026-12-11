# Ersatzlieferung: Projektzuordnung nach Retoure – 11.12.2026 (19.0.5.178.25)

Ausgangs-SHA 0edbcbc5427ebabc8135732923794fd0740edf7d, nur agent/leitfaden-gesamtstand.

## Nachweis und operative Fehlerkorrektur (Punkte 4, 11, 13)

Die Projektzuordnungsliste summierte historische Brutto-Projektmengen ohne
Rücksendungen. Nach sechs gelieferten, zwei zurückgesandten und zwei
nachgelieferten Stück konnten die Ersatzteile deshalb fälschlich als freier
Lagerbestand auf der neuen Projektzuordnungsliste erscheinen. Das ist aus
dem tatsächlichen Methodenkörper reproduziert, kein Befund an Produktivdaten.

Die bestehende operative Zuordnungsroutine liest jetzt ausschließlich gebuchte,
eindeutig verknüpfte Lieferantenretouren mit protokollierter Projektfreigabe
(return_release), identischem Bedarf, Produkt und Bedarfseinheit sowie
Ursprungsbewegung der früheren Zuordnungsliste. Sie zieht diese einmal von
der historischen Projektzuordnung ab (Untergrenze null); Restbedarf wird
weiterhin je aktuellem Picking einmalig verbraucht. Keine Änderung von
Mengenbuchungen, Lagerbewertungen, Bestellhistorien, Originalzuordnungslisten,
Angebots-/Technikreferenzen oder Rechnungen. Nicht verknüpfte Altretouren,
Kommissionierung und nicht gebuchte Retouren lösen keine Freigabe aus.
Dieses Paket korrigiert die Zuordnungsliste, nicht die gesamte Dispositions-
oder Mehrfachallokationslogik. Bereits falsch gedruckte Listen bleiben bestehen;
historischer Abgleich und ggf. Retouren von Überlieferungsmengen gesondert prüfen.

## Tatsächliche Prüfungen

Ausgangs-SHA: GitHub Schnelltests 48778347403 und Community 48778347391
beide success. Gelesene Python-Logs: 634 Tests, 2 übersprungen (Chromium).
Native Logs: 289 Tests, 0 Fehler/Failures, 5 PostgreSQL-Paralleltests.
Die separat bewusst als offen geführten Sollproben scheitern weiterhin:
Bestellaggregation 7 statt 3, gemeinsame Mindestbestandsergänzung in Batch
und sequenziell 20 statt 15. Gesamter grüner Workflow ist keine Vollabnahme.

Lokal isoliert: tatsächlicher alter Methodenkörper mit erweiterter Regression:
5 von 12 Prüfungen schlagen fehl; neuer Methodenkörper 12 von 12 erfolgreich,
Syntaxprüfung der rekonstruierten Methode und Testdatei erfolgreich.
Neue native Regression im vorhandenen TestSabStandardStockUomBridge:
6 Stück empfangen, 2 zurückgeben, Restwareneingang berechtigt wiederherstellen,
2 Teilbuchungen zu je 1, Zuordnungslisten, Reservierung, historische Liste,
Rechnungstrennung und eingefrorene Angebots-/Technikbasis prüfen.
Native Regression und vollständige Syntax/Suite des neuen SHA in CI nachweisen;
lokal kein Odoo-Import vorhanden. GitHub-API verfügbar, direkter Git-Zugang
scheitert an DNS-Auflösung. Isolierter SHA-basierter Kandidat, kein vollständiger
lokaler Checkout. Chromium/Playwright startet; Navigation zum Odoo.sh-
Entwicklungszweig scheitert mit ERR_BLOCKED_BY_ADMINISTRATOR. Keine
authentifizierte Sitzung, Build-ID oder Odoo.sh-Protokolle abrufbar.
Keine zweite Automation, keine Produktivdaten, kein Merge/Force-Push.

Nächster Schritt: CI des neuen SHA auswerten, operative Bestellaggregation
mit Mehrfachallokationen bzw. deren gemeinsame Bestands-/Kostenlogik, Matrix
und NTG. Keine Vollabnahme ohne native, Odoo.sh- und GUI-Nachweise.
