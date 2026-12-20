# 19.0.5.178.227 – Wareneingang: eindeutige Netto-EK-Bewertung in Firmenwährung

Ausgang: `74a73762cdc91eefbe2579c2803d71f5efdc1da5`, ausschließlich Entwicklungsbranch `agent/leitfaden-gesamtstand`.

## Operative Änderung
- Version .226 prüft Firmenwährung bei Erzeugung und vor Freigabe/Versand, nicht bei allen neuen Buchungen bereits bestätigter Bestellungen. Die Projekt-Lagerbrücke übernahm den rabattierten Preis ohne Währungsprüfung und konnte bei fehlender Preisquelle auf null fallen.
- Projektwareneingang prüft vor der direkten nativen Eingangsbuchung mit positiver Menge die Preisquelle, Firma, Währung, Artikel, Preis, Rabatt und Einheitenumrechnung. Die neue Journalbuchung prüft die Bewertung nochmals. Keine automatische Kursumrechnung.
- Freier Lagerzugang prüft die Firmenwährung ebenfalls vor nativer Buchung und vor neuer Spiegelbuchung. Expliziter Nullpreis und 100 % Rabatt bleiben zulässig.
- Bestehende Journalereignisse werden nicht neu bewertet, Retourenpfade bleiben unverändert. Kein Eingriff in operative Bestell- oder Buchungshistorien.
- Zwei vorhandene native End-to-End-Regressionen erweitert: Fremdwährungsanomalie in bestätigter synthetischer Projekt- bzw. Lagerbestellung, Buchung verweigern, Mengen/Journal prüfen, gültige Währung im Test wiederherstellen und regulären Teil-/Restwareneingang weiter prüfen. Nur die Testfixture simuliert per SQL den fehlerhaften Altzustand.

## Nachweise / Grenzen
- Ausgangs-Commit .226: GitHub Schnelltests [50634335495](https://github.com/spreyer-prog/sab-p/actions/runs/50634335495) und [Community 50634335544](https://github.com/spreyer-prog/sab-p/actions/runs/50634335544) erfolgreich. Tatsächlich gelesene Logs: 1.902 Python-Tests gemeldet; 21 JavaScript-Prüfungen; 434 native Tests ohne Fehler, 8 PostgreSQL-Tests, zwei Mindestbestandsprüfungen. Materialmatrix im Community-Browser inklusive Mengenbearbeitung, Lieferantenzuordnung, Austausch und Entfernung erfolgreich.
- Neuer Kandidat: 10 isolierte lokale Tests der Bewertungsfunktionen erfolgreich, beide neuen Dateien per py_compile geprüft und Blob-SHA abgeglichen. Die vorhandene isolierte Lagerzusatz-Regression erweitert. Neue vollständige CI und native Tests separat nachzuweisen; lokale Odoo/PostgreSQL-Laufzeit fehlt.
- Chromium gestartet, Live-Navigation auf Odoo.sh-Entwicklungsbranch mit ERR_BLOCKED_BY_ADMINISTRATOR gescheitert. Keine authentifizierte Sitzung, keine Build-ID, keine install.log/odoo.log gelesen. Direkter Git-Checkout DNS-Fehler; isolierter SHA-gebundener Arbeitsstand via GitHub Git-Daten. Keine Produktivdaten.
- Native Aggregation bleibt fachlich offen: tatsächliche Diagnose .226 weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Die operative Erzeugung baut je Bedarf eine Bestellposition; persistierte Zuordnung, Rückbezug, Mengenrechnung und native Bewegungszuordnung verlangen eine Einzelzuordnung. Kein Umgehen dieser Schutzmechanismen. Zusammenhängender Umbau dieser Pfade einschließlich Ampel, Mindestbestand, Wareneingang/Retoure und Rechnungsabgleich erforderlich. Revisionsübergreifende Nachtragsabrechnung und Enterprise-Gesamtabnahme ebenfalls offen.
