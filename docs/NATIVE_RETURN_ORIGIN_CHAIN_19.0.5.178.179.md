# Herkunftskette gebuchter Retouren – 19.0.5.178.179

## Ausgang und Nachweis

18.12.2026, ausschließlich `agent/leitfaden-gesamtstand`, Ausgangscommit `5d21e4f908dc2de287fa8f9162c28f5e5d4d115e`. GitHub-API bestätigt den Branch und beide Workflows des Ausgangscommits als completed/success: Schnelltests [50252080788](https://github.com/spreyer-prog/sab-p/actions/runs/50252080788), Community [50252080753](https://github.com/spreyer-prog/sab-p/actions/runs/50252080753). Gelesene Jobs 154989641839, 154989641513 und 154989641741: 1609 Python-Testfälle, JavaScript 8/8 und 9/9, 407 reguläre native Tests ohne Failures/Errors, fünf PostgreSQL-Tests, zwei Mindestbestandsproben PASS, tatsächliche Community-Matrix-GUI inklusive Technikfreigabe, Einkaufsrolle und dauerhafter Lieferantenzuordnung PASS. Beide separaten nativen Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Commitstatus-Liste leer. Kein Enterprise-Abnahmenachweis.

## Operative Korrektur

Der bestehende Mengenleser prüfte bei positiver zählender Bewegung nur deren eigene Identität; eine Retoure der Retoure konnte trotz unzutreffender Herkunft in die Empfangsmenge eingehen. Bei negativer Bewegung war die Prüfung auf den unmittelbaren Ursprung begrenzt. Die bestehende Prüffunktion verfolgt jetzt die ganze Herkunftskette abgeschlossener Bewegungen bis zur ursprünglichen Bestellposition, prüft dieselbe Firma, Artikel und Materialzuordnung, weist fremde, fehlende oder zyklische Ursprünge ab und lässt fehlende direkte Bestelllinks in Zwischenstufen nur bei belegter Wurzel zu. Keine Änderung der nativen Zählregeln, der Ledger-/Lagerbuchung, Altbestandsbehandlung oder historischen Daten. Direkter Zugang und ursprüngliche Retoure werden weiterhin akzeptiert. Diese Prüfung ist bereits über den Mengenleser in Wareneingang, Bestellfortschritt und Drei-Wege-Abgleich eingebunden.

## Tests und Grenzen

Lokale isolierte Methodenkörper: 7/9 gezielte Fehlerproben scheitern auf dem Ausgang, 9/9 bestehen auf dem Kandidaten. Bestehende und neue Mengenleser-Regressionen 14/14 bestanden, einschließlich positiver Gegenretoure, weiterer Retoure, fremder Herkunft, Zyklus und freiem Lagerartikel. Python-Syntax der isolierten Methoden und Testdatei bestanden. Vorhandene native Teil-/Restwareneingangsregression um zwei Fehler-Injektionen in den tatsächlichen Mengenleser mit synthetischen Testdaten erweitert. Vollständige Kandidaten-CI und echte native Ausführung noch offen; keine Behauptung einer durchgängig buchbaren Gegenretoure.

Chromium 144 tatsächlich gesteuert; Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Direkter Git- und Odoo.sh-Zugang DNS fehlgeschlagen; keine lokale Odoo-Laufzeit, authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs. Isolierter SHA-basierter Arbeitsstand, keine parallele Schreibübernahme. Keine historischen oder produktiven Datenänderungen, kein Merge.

## Offen

Keine native Mehrfachallokation umgesetzt. Die bisherige Bestellzeilenerzeugung pro Bedarf, reziproke Identitätsprüfung und Lagerzuordnung sind weiterhin 1:1. Operative Umstellung für mehrere Bedarfe, Projekt-/Lagerallokationen, Wareneingang, Retouren, Mindestbestandsplanung, Rechnungszuordnung und revisionsübergreifende Nachtragsabrechnung bleibt offen. Nächster Schritt: nach tatsächlicher Kandidaten-CI mehrbedarfsfähige Bestellerzeugung zusammen mit der notwendigen bedarfsspezifischen Bewegungszuordnung umsetzen, nicht bloß Lieferantenbeleg gruppieren. Keine vollständige Abnahme.
