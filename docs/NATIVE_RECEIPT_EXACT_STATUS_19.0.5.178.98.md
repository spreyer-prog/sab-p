# Exakter Material-Empfangsstatus – 14.12.2026

Ausgang: `40a846499f3a3b1176e16004631b24fa21bca9e2`, ausschließlich `agent/leitfaden-gesamtstand`. Beide Ausgangs-CI-Läufe erfolgreich: Schnelltests 49315207502 (1143 Tests, 6 übersprungen), Community 49315207430 (364 native Tests ohne Fehler, 5 PostgreSQL-Tests, beide Mindestbestandsproben PASS). Die separat ausgeführte Aggregationsprobe bestätigt weiterhin 7 statt 3 Bestellzeilen. Keine Odoo.sh-Statusmeldung am Commit.

## Befund und Korrektur

In `sab_odoo_purchase_bridge_runtime.py` und `sab_odoo_stock_bridge.py` wurde der Materialbedarfsstatus nach nativer Buchung direkt aus `qty_received >= product_qty` in der Bestelleinheit bestimmt. Auch die sichtbare Materialstatusanzeige verwendete diese gerundete Menge. Bei einem Pack mit 250 Stück sind 249/250 = 0,996 Pack; ein auf zwei Stellen gerundeter Wert von 1,00 darf den letzten offenen Artikel nicht als geliefert ausweisen. Die bereits vorhandene exakte Bewegungsumrechnung des operativen Wareneingangsdialogs wird jetzt auch für beide Statusgrenzen und die Anzeige genutzt, mit Prüfung des reziproken Materialbezugs, Produktidentität, kompatibler Einheiten und endlicher Mengen. Fehlende/ungültige Bezugsdaten bestätigen keine Lieferung. Die bestehenden Reservierungs-, Ledger-, Preis-, Retouren- und Abrechnungsprozesse bleiben unverändert. Kein Eingriff in historische Datensätze, keine automatische Migration und keine Änderung an Produktivdaten.

## Tests und Grenzen

Zehn isolierte lokale Prüfungen der Kandidaten-Helfer mit Modelldoppeln erfolgreich (exakte statt gerundete Menge, vollständige Lieferung, Retourenrest, Nullmenge, Überlieferung, negative Nettomenge, ungültige Zuordnung/Mengen, nicht unterdrückter Zugriffsfehler); Syntax des isolierten Skripts geprüft. Fünf isolierte Regressionen im Repository ergänzt, ebenso eine echte Odoo-Regression im bereits verpflichtend ausgewählten TestSabStandardStockUomBridge: 250er Pack, erster Zugang 249, Rest 1, Retoure 1, tatsächliche Reservierungen und unveränderte Angebots-/Technikbasis, keine Eingangsrechnung. Der konkrete native Rundungspfad muss durch den neuen CI-Lauf noch bestätigt werden. Keine lokale Odoo-Runtime. GitHub-API verfügbar; DNS für www.odoo.sh und github.com fehlgeschlagen, Chromium installiert, kein authentifizierter Odoo.sh-Browser, kein Build-/Logzugriff. Frühere parallele Entwicklungsautomation deaktiviert. Keine vollständige Abnahme.

## Nächster Schritt

Native Bestellaggregation bleibt offener Hauptfehler. Für sieben echte Materialbedarfe muss die einzelne Rückwärtsrelation durch eine mengenbezogene Mehrfachzuordnung ersetzt und vor Freigabe, Wareneingang, Retouren, Storno und Rechnung durchgängig geprüft werden. Keine bloße PDF-Gruppierung und keine rückwirkende Zusammenführung. Auch die revisionsübergreifende Nachtragsabrechnung und die Kundenlieferschein-Gesamtabnahme bleiben offen.
