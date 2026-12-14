# Nachtragsabrechnung: Mengen- und Herkunftsprüfung – 19.0.5.178.89

Ausgang: `38f8201a79d2899b064893376587086293b1a551`, nur `agent/leitfaden-gesamtstand`. GitHub-API verfügbar; direkter DNS-Zugriff auf GitHub und Odoo.sh nicht möglich. Chromium/Playwright gestartet, tatsächliche Navigation auf die Branchseite mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Odoo.sh-Logs. Keine lokale Odoo-Laufzeit. SHA-basierter isolierter Kandidat. Bestehender PR #1 nicht verändert.

## Verifizierter Ausgang
- [Schnelltests 49223129917](https://github.com/spreyer-prog/sab-p/actions/runs/49223129917) und [Community 49223129985](https://github.com/spreyer-prog/sab-p/actions/runs/49223129985) abgeschlossen/success.
- Gelesene Logs: 1083 Python-Tests, 6 übersprungen; 354 native Odoo-Tests, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben ohne Fehler.
- Separate strikte native Projektaggregation scheitert weiterhin: AssertionError 7 != 3. Keine Aggregationsabnahme.

## Operative Änderung
Bei offenen technischen NTG konnte eine Rechnung mit 11 Einheiten gegen eine beauftragte Menge von 10 als Teilrechnung durchgehen, wenn eine zweite Vertragsposition offen blieb. Negative Mengen konnten ebenfalls das mengenbezogene Ergebnis verfälschen; eine einzelne native Verkaufspositionsverknüpfung garantiert nicht, dass die Rechnungszeile tatsächlich denselben Artikel, dieselbe Firma oder Währung verwendet.

Im bestehenden nativen Buchungsschutz wird die Herkunft vor Mengenaddition geprüft. Nicht endliche oder negative relevante Rechnungs-/Umrechnungsmengen werden abgewiesen. Bei einer neuen positiven Rechnungsmenge darf die tatsächlich bereits gebuchte Nettomenge plus die aktuelle Menge nicht über der beauftragten Positionsmenge liegen; auch bei offener weiterer Position. Eindeutige Teilrechnungen, normale positive Gutschriften, native Mengenumrechnung und Abschlagspositionen behalten ihre bisherige Behandlung. Unbeteiligte Entwürfe werden nicht einbezogen. Die Prüfung greift nur für den bereits vorhandenen Schutzbereich offener technischer NTG; keine allgemeine neue Abrechnungsregel und keine Änderung historischer Rechnungen. Negative oder mehrdeutige Altbelege sind kaufmännisch über Standardkorrekturprozesse zu klären, nicht automatisch umzuschreiben.

## Prüfungen
14 lokale isolierte Prüfungen der geänderten Methodenkörper, inklusive normaler Teil-/Schlussmengenermittlung, negativer Mengen, fehlerhafter Umrechnung, falscher Identität und Übermenge; Ausgang 7 Fehlschläge und 1 Fehler, Kandidat alle bestanden. Python-Syntax der isolierten Ausschnitte geprüft. Die bestehende Repo-Testdatei um sechs Methoden erweitert. Native E2E-Regression mit zwei Vertragspositionen (10 und 2), 11 und 1 zurückweisen, negative Menge zurückweisen, 4 und 1 tatsächlich buchen und Original unverändert prüfen. Native Kandidaten-CI noch nicht ausgeführt/verifiziert. Keine Behauptung, dass produktive historische Rechnungen betroffen sind.

## Offen
Verbindliche Fakturierung dokumentierter genehmigter Nachträge mit revisionsübergreifender Anrechnung, projektbezogene 7→3-Aggregation, Kundenlieferscheine, GUI- und Odoo.sh-Abnahme. Kein Merge, keine Änderung an main, keine Produktivdaten.
