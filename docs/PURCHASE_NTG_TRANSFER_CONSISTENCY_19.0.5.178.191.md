# Konsistenz der operativen Einkaufsnachtragsübernahme – 19.0.5.178.191

18.12.2026. Nur agent/leitfaden-gesamtstand. Ausgang: 76a18643998c379107cba3be30e7a4e1054a74d9.

## Ausgangsnachweise
GitHub-Schnelltests 50386109094 und Community 50386109004 completed/success.
Gelesene Logs: 1652 isolierte Python-Prüfungen (Workflow success), 21 JS-Tests,
420 reguläre native Tests ohne Failures/Errors, 8 PostgreSQL-Tests,
4 reale ORM-Sitzungsszenarien, beide Mindestbestandsproben PASS, die
bestehenden Matrix-GUI-Proben PASS. Die gesonderten Diagnosen
KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1 bleiben offen.
Grüne Workflows sind damit kein Aggregations- oder Gesamtabnahmenachweis.

## Operative Korrektur
Die Preisvorschau und die tatsächliche Übernahme eines Kalkulationstreffers
müssen einen positiven VK nach Währungsrundung ergeben. Vor dem Anlegen der
Nachtragsposition wird die aktuelle Vorschau serverseitig neu berechnet.
Die tatsächlich erzeugte Position muss mit dieser Menge, EK, Einzel- und
Gesamt-VK übereinstimmen, andernfalls wird die gesamte Übernahme im vorhandenen
Savepoint zurückgerollt. Dies ist ein aktueller serverseitiger Vergleich,
kein Nachweis, dass eine früher angezeigte Browser-Vorschau unverändert ist.
Bestehende idempotente Wiederöffnung bleibt erhalten. Manuelle Nachkalkulation
prüft bereits beim Öffnen und Anwenden den physischen Ursprung und den aktiven
Bedarf über dieselbe Prüfung wie der Katalogtreffer. Die Bedarfsidentität
(ein eindeutiger nicht optionaler Bedarf aus demselben Paket, Produkt, Menge,
Einheit und EK) ist mit der kaufmännischen Freigabe harmonisiert.
Keine historische oder produktive Datenänderung, keine automatische Rechnung,
kein Versand, keine Freigabe der verbindlichen Abrechnungsgrundlage.

Lokal sechs isolierte Python-Tests an den drei Kandidaten-Helfern mit
synthetischen Testdoppeln und Syntaxprüfung dieser lokalen Dateien bestanden.
Ausgangs-Helfer akzeptiert reproduzierbar null VK, unter Cent gerundete Null
und zwei negative Materialfaktoren. Native Regression erweitert: absichtlich
abweichende Preisvorschau, Rückabwicklung aller neuen Angebotszeilen, danach
richtiger Preis und normale Übernahme. Vollständige Kandidaten-CI und native
Ausführung noch nicht nachgewiesen.

## Umgebung und Grenzen
GitHub-API verfügbar, direkter Git-/Odoo.sh-DNS gescheitert. Chromium 144
tatsächlich über Playwright gestartet; Odoo.sh-Navigation meldet
ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder
Enterprise-Logs. Lokales Odoo/PostgreSQL nicht verfügbar. Offener PR nicht
bearbeitet. Kein Merge, kein Force-Push. Aggregation und revisionsübergreifende
verbindliche Abrechnung bleiben die wesentlichen offenen Funktionspakete.
