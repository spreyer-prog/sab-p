# 19.0.5.178.237 – Projektmaterialmatrix über mehrere Aufträge (21.12.2026)

Ausgang: d74a0aaa702fcb86b3221b41dfad7c99347be8af / 19.0.5.178.236. Nur agent/leitfaden-gesamtstand.

## Operativer Umfang
Projekt > Materialmatrix: ein Auftrag weiterhin direkt bearbeitbar; mehrere sichtbare bestätigte Aufträge der aktiven Firma öffnen eine gemeinsame lesende Übersicht mit dynamischen Verteilerspalten inklusive Auftragsreferenz, Artikelmengen, Angebots-/Technik-/aktuellem EK sowie vorhandenen Beschaffungsinformationen. Dieselben Datenrenderer und Excel-Export mit drei Tabellen werden verwendet. Keine neuen Material- oder Bestellzeilen, keine Freigabeänderung, kein Eingriff in Buchungen. Auftragsbezogene Bearbeitung bleibt erreichbar. Keine implizite Vertragsrevision: mehrere bestätigte Aufträge derselben Revisionskette sowie fehlende/mehrdeutige Einzelstücklisten blockieren projektweite Summierung und Download. Unbekannte Referenzstände bleiben unbekannt. Die Übersicht umfasst nur lesbare bestätigte Aufträge, keine fremden Firmen oder NTG-Prüfentwürfe; kein sudo.

## Nachweise / Grenzen
- Ausgang: Schnelltests 50705072324 success (1967 Python-Testfälle, JS erfolgreich), Community 50705072325 success (440 native Tests, 0 Fehler; 8 PostgreSQL-Paralleltests, 4 reale ORM-Parallelfälle, 2 Mindestbestandsfälle, Matrix-GUI erfolgreich). Logs beider Workflows gelesen.
- Lokale Kandidatenprüfung: Python-Syntax des neuen Modellfragments, sieben isolierte Umfangs-/Revisions-/Zugriffsregressionen gegen die tatsächliche Prüffunktion mit Testdoppeln bestanden.
- Zwei neue native Regressionen im bestehenden Cabinet-first-Test: zwei unabhängige Aufträge mit identischem Verteilernamen und 120/140 EUR Sollvergleich, Excel, Auftragsnavigation; unvollständiger Projektumfang sperrt Export. Kandidaten-CI und GUI noch separat nachzuweisen. Projektweiter Umfang ist nur Übersicht, keine projektübergreifende Sammelbearbeitung.
- GitHub-API erreichbar. Git-DNS und Odoo.sh-Navigation nicht verfügbar; Chromium gestartet, ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Protokolle; kein Odoo/PostgreSQL lokal.
- Projektübergreifende Bestellaggregation bleibt offen: Ausgangsdiagnosen KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine vollständige Abnahme, keine produktiven oder historischen Änderungen.
