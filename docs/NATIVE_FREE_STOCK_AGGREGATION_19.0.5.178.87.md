# Native Bündelung freier Lagerzusätze – 19.0.5.178.87

## Ausgang und Prüfgrenzen

Ausschließlich Branch `agent/leitfaden-gesamtstand`; Ausgangs-HEAD `487b7900c995f43ed3a1ff062dc7bebb28d7c0d5`. Vorherige parallele Entwicklungsautomation deaktiviert. GitHub-API verfügbar, direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen. Chromium/Playwright lokal gestartet; die angeforderte Branchseite wird mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log gelesen. Kein lokales Odoo/PostgreSQL. Isolierter SHA-basierter Arbeitsstand.

Ausgangs-CI: [Schnelltests 49208253764](https://github.com/spreyer-prog/sab-p/actions/runs/49208253764), [Community 49208253745](https://github.com/spreyer-prog/sab-p/actions/runs/49208253745), beide success. Gelesene Logs: 1072 Python-Tests, 6 übersprungen; 354 native Odoo-Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Gesonderte Projektaggregation bleibt KNOWN_FAIL_7_INSTEAD_OF_3, nicht fachlich abgenommen. Kein Odoo.sh-Commitstatus.

## Operative Änderung

Der bestehende Dialog für freien Lagerbestand erzeugt eine native Bestellposition. Bei genau einer kompatiblen vorhandenen freien Lagerposition desselben unversendeten Entwurfs wird die neue Menge unter den bestehenden Bestell-/Produktgates auf dieser Position gebündelt. Die frisch angelegte Zwischenzeile wird vor Transaktionsabschluss entfernt; der abgeschlossene Wizard verweist auf die tatsächliche verbleibende Zeile. Keine automatische Bereinigung vorhandener Duplikate oder historischer Belege. Projektpositionen werden ausdrücklich nicht gebündelt. Keine anderen Bestellungen, Lagerbewegungen oder Rechnungen werden verändert.

Gleicher Lieferantenartikel, Produkt, Einheit, Text, Netto-Einzelpreis, Rabatt, Steuer-/Geschäftskonditionen und automatisch ermittelter Lieferkalendertag erforderlich. Der neue Wizard-Eintrag hat keine individuelle Uhrzeit; der vorhandene genaue Lieferzeitpunkt bleibt unverändert. Mehrdeutige Kandidaten, Abschnitte/Notizen, Sonderrouten, Verpackungs- und analytische Zuordnungen oder Bewegungs-/Rechnungshistorie bleiben getrennt. Nach nativer Neuberechnung werden Preis, Rabatt, Termin, Steuerkonditionen, Menge und monetäre Summen erneut geprüft. Bei Abweichung wird nur die Bündelung zurückgerollt; beide Einzelzeilen bleiben erhalten. Kein Merge historischer Bestellungen und kein Eingriff in Buchungshistorien.

## Nachweise

Sechs lokale isolierte Python-Tests der beiden neuen Dateien erfolgreich; Python-Syntax dieser Dateien geprüft. Native bestehende End-to-End-Regression erweitert: zwei Lagerzugaben 2+3 derselben Konditionen ergeben eine freie Zeile 5, wiederholte Übernahme ohne Mehrmenge; abweichender Preis bleibt getrennt; anschließende echte Teil-/Restwareneingänge, Retoure, Projektreservierung und Lager-/Rechnungsabgleich wie bisher. Native Kandidaten-CI muss diesen Ablauf noch nachweisen. Keine lokale Odoo-Runtime, keine GUI-Abnahme.

## Offen

Projektübergreifende 7→3-Aggregation erfordert weiterhin mengenbezogene Mehrfachallokation einschließlich Projekt-/Verteilerbedarf, Lagerbewegungen, Retouren, Ampel und Rechnungsabgleich. Keine vollständige Abnahme, kein Merge nach main, keine Produktivdatenänderung. Nächster konkreter Schritt: native Kandidaten-CI prüfen und die projektbezogene Allokation in einem abgestimmten Funktionspaket entwickeln, statt singuläre Bedarfslinks zu überschreiben.
