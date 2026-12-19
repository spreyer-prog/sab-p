# Direkte technische Materialentfernung je Verteiler – 19.0.5.178.187

18.12.2026, Ausgang 693c6342712f9e6ce4f78d2dbea9e060a1791815, nur agent/leitfaden-gesamtstand.

## Nachweise des Ausgangsstands

- GitHub [Schnelltests 50342689954](https://github.com/spreyer-prog/sab-p/actions/runs/50342689954) und [Community 50342689937](https://github.com/spreyer-prog/sab-p/actions/runs/50342689937) completed/success. Gelesene Logs: 1648 Python-Testfälle, 18 JS-Prüfungen, 416 native Tests ohne Fehler, 8 PostgreSQL-Tests, 4 reale ORM-Sitzungen, beide Mindestbestandsproben PASS.
- Echte Community-GUI: direkter UV1-Austausch bestanden, UV1 84, UV2 60, UV3 80; Angebotsbasis 180, aktuell 224, Technikstand UV3 90. Die getrennten Aggregationsdiagnosen bleiben KNOWN_FAIL 7 statt 3 und 2 statt 1.
- Chromium 144 tatsächlich gestartet, Odoo.sh-Branch-URL ERR_BLOCKED_BY_ADMINISTRATOR; Git-/HTTP-DNS fehlgeschlagen, lokales Odoo/psql nicht verfügbar. Keine Odoo.sh-Statuschecks am Ausgangscommit.

## Änderung

Neben Tauschen erscheint Entfernen ausschließlich bei positiven nativen Artikelmengen in bearbeitbaren technischen Verteilern. Die explizite Verteilerauswahl öffnet den bestehenden auditierten Entfernungsdialog mit unveränderlicher Auswahl, Pflichtbegründung, Kostenvorschau und ausdrücklicher Bestätigung. Artikelidentität und aktuelle Zuordnungen werden für beide direkten Aktionen nach der bestehenden Schrank-/Auftragssperre erneut aufgelöst. Kein automatisches Löschen durch den Link. Andere Verteiler, Angebotsreferenz und freigegebene Technik-/Einkaufsstände unverändert. Keine Erweiterung der Berechtigungen oder Änderung historischer Buchungen.

Lokal 5 isolierte Renderer-/Dispatch-Helferprüfungen, 6 JS-Parserfälle sowie Syntaxprüfung der lokalen Ausschnitte erfolgreich. Kein vollständiger lokaler Odoo-Lauf. Bestehende Renderer-/JS-Tests erweitert und echte native Regression mit Rollen-, Fremd-, Freigabe-, Bestätigungs- und Aktualitätssperren, Kosten und Audit ergänzt. Echte Community-GUI soll nach bisherigem UV1-Austausch ausschließlich UV2 entfernen: UV1 84, UV2 0, UV3 80; Angebot 180, aktuell 164, Technikstand UV3 90; unveränderte sonstige Materialpositionen und Revisionen. Zusätzlicher Marker verpflichtend. Neue CI und Enterprise-Abnahme offen.

Die native projektbezogene und projektübergreifende Bestellaggregation sowie die revisionsübergreifende Nachtragsabrechnung bleiben offen. Dieses Paket ist keine vollständige Abnahme. Kein Merge, kein Force-Push, keine zusätzlichen Automationen.
