# Kundenlieferentwurf: aktuelle Route und Fertigproduktidentität – 21.12.2026

Ausgang `627d7e863942ac4e50c0ea061efef668677102ed`, Modul 19.0.5.178.245, ausschließlich
`agent/leitfaden-gesamtstand`.

## Operative Korrektur

Die gemeinsame Prüfung offener Kundenlieferentwürfe vor Druck, QWeb-Ausgabe,
Bestandsübersicht und erneuter Reservierung prüfte bisher nicht die aktuelle
native Auslieferungsroute, die aktuelle Material-/Gehäusezuordnung und direkte
Bewegungsketten vollständig. Die eigentliche Buchung besaß zusätzliche
Sperren; der Entwurf konnte dagegen noch als gültig erscheinen.

Die gemeinsame Prüfung verwendet jetzt dieselbe bestehende Lagerzulässigkeit
wie der Erstellungsdialog (aktive einstufige Kundenauslieferung, Firma, Lager,
interne Quelle) und prüft das aktuelle firmenspezifische Kundenlager auch bei
unveränderter Kundenidentität. Das Fertigprodukt darf nicht zu den tatsächlichen
Materialartikeln oder dem Gehäuse gehören. Native fremde Bewegungsketten und
abweichende Endziele sperren die direkte Auslieferung. Die Sperre gilt für
Entwürfe und bereits reservierte, noch nicht gebuchte Lieferungen; sie ändert
keine Mengen und löst keine Reservierungen, Retouren oder Buchungen aus.
Rücknahmen verbleiben im bestehenden Rücknahmepfad. Bereits gebuchte
Lieferscheine verbleiben im bestehenden historischen Nachweispfad.

## Nachweise

Ausgangs-SHA: Schnelltests 50840367842 und Community 50840367855
completed/success. Gelesene Logs: 2050 Python, 21 JS, 444 reguläre native
Odoo-Tests, 8 PostgreSQL-Tests, 4 reale ORM-Parallelfälle, 2 Mindestbestandsproben
und Community-Matrix-GUI erfolgreich. Separate Aggregationsdiagnosen
7 statt 3, 2 statt 1, gemischte Projekt-/Lagermenge 2 statt 1 weiterhin negativ.

11 isolierte Python-Prüfungen des Kandidaten (einschließlich sechs
Teilprüfungen der Bewegungskette) bestanden; dieselben Tests am ursprünglichen
Methodenkörper mit 14 fehlgeschlagenen Assertions/Subtests. Verwendet wurden
die kopierten tatsächlichen Methodenkörper und synthetische Testdoppeln.
Python-Syntax dieser Fragmente und der Testdatei geprüft; Testdatei Git-Blob
e27f7753ee17a15056db28768ee39a33898832d0. Bestehende native Regression für
tatsächliche Änderung des Kundenlagers, QWeb-Sperre und erneute Reservierung
mit unverändertem Bestand ergänzt; neue vollständige CI und Enterprise/GUI
noch offen. Keine vollständige lokale Modulinstallation.

GitHub lesbar; direkter Checkout und Odoo.sh-HTTP wegen DNS nicht möglich.
Chromium 144.0.7559.96 tatsächlich gestartet, Odoo.sh-Navigation
ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID,
install.log oder odoo.log. Kein lokales Odoo/PostgreSQL. Externe parallele
Arbeitsverzeichnisse nicht einsehbar; offener PR #1 unangetastet.
Keine historischen oder produktiven Datenänderungen.

## Grenzen

Die native Mehrfachallokation ist weiterhin nicht operativ implementiert.
Die drei separaten Aggregationsfehler und die revisionsübergreifende
Nachtragsabrechnung bleiben offen. Dieses unabhängige Paket behebt einen
konkreten Entwurfs-/Druck-/Reservierungsfehler, nicht die Gesamtanforderung.
