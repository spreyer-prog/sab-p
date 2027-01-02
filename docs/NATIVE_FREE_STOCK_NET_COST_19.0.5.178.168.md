# 17.12.2026 – Netto-EK bei freiem Lagerzusatz absichern (19.0.5.178.168)

Ausgang `41c8a5ed4ca3df3ae3f73f2b03a29f5ce45eb7ca`, ausschließlich `agent/leitfaden-gesamtstand`. GitHub-Schnelltests [50131055766](https://github.com/spreyer-prog/sab-p/actions/runs/50131055766) und Community [50131055871](https://github.com/spreyer-prog/sab-p/actions/runs/50131055871) completed/success. Gelesene Logs: 1.532 Python-Tests, JavaScript-Job success, 400 reguläre native Tests ohne Failures/Errors, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Live-Matrix-GUI inklusive dauerhaftem Lieferantenartikel und UV3-EK 60/90/80 PASS. Separate Aggregationsproben KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine Odoo.sh-Statusmeldung zum Ausgangscommit.

## Operative Korrektur

Die vorherige Prüfung freier Lagerzusätze validierte den Einzelpreis, nicht den Rabatt bzw. resultierenden Netto-EK. Der native Spiegelbuchungspfad berechnete den Netto-EK ohne Prüfung. Ein gemeinsamer Prüfpfad weist nicht endliche Preise/Rabatte/Netto-EK, negative Preise und Rabatte über 100 Prozent ab. Gültige Nullpreise, 100 Prozent Rabatt sowie rechnerisch gültige negative Rabatte (Zuschläge) bleiben möglich. In offenen Entwürfen werden Preis-/Rabattänderungen sofort geprüft; derselbe Helfer gilt bei Bestellfreigabe bzw. bisheriger Quellenprüfung und vor neuem direkten Wareneingang. Die Spiegelbuchung verwendet den geprüften Netto-EK. Abgeschlossene Buchungen werden nicht verändert und Retouren werden nicht anhand heutiger Einkaufskonditionen neu bewertet. Keine Änderung der Mengen-/Projektzuordnung, keine automatische Rechnung.

## Prüfstand

Lokal synthetischer Vergleich der vorherigen Preisprüfung plus ursprünglicher Bewertungsformel mit dem Kandidaten-Helfer: 6 reproduzierte Fehler-Subfälle (Rabatt über 100, nicht endliche Rabatte und Rechenüberlauf); 14 Kandidaten-Subfälle bestanden (5 gültige, 9 ungültige). Kein lokaler Odoo-Test, keine native Fehlerreproduktion für den neuen Kandidaten. Bestehende isolierte Regression ergänzt, einschließlich fehlender Spiegelbuchung bei ungültigem Preis. Native Tests ergänzt: echte Entwurfszeile mit Rabatt, unzulässige Preis-/Rabattänderungen mit Rollback, reale Teil-/Restwareneingänge und Retoure mit freiem Lager-EK 20 bei Einzelpreis 25 und Rabatt 20 Prozent. Neue vollständige CI und Enterprise noch nicht nachgewiesen.

## Grenzen / weiterer Schritt

GitHub-API verfügbar; direkter Git-Checkout scheitert an DNS. Chromium 144.0.7559.96 gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID, install.log oder odoo.log. Isolierter SHA-basierter Git-API-Arbeitsstand; keine lokale Odoo-Laufzeit. Nur Fast-Forward unter erwartetem Ausgangs-SHA, keine Produktiv- oder Historienänderung.

Native Projekt-Bestellerzeugung verwendet nach wie vor eine Position je Bedarf. Persistente Mehrfachallokation einschließlich Lager, Retouren, Mindestbestand und Rechnungszuordnung bleibt offen; dieses Paket ist keine Umsetzung der Aggregation. Vollständige revisionsübergreifende Abrechnung und Enterprise-Abnahme offen.
