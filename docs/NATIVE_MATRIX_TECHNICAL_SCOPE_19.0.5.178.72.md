# Materialmatrix: deterministische Auswahl und native Regression – 19.0.5.178.72

## Ausgang und tatsächlicher Fehlerbefund (13.12.2026)

Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand, Basis ae2fcd576cec7a717999c7f880450f6d3ce283c8 (178.71). Die vorherige parallele Entwicklungsautomation ist laut Aufgabenübersicht pausiert; direkter Git-Transport scheitert an DNS, daher SHA-gebundener isolierter API-Arbeitsstand. Keine Produktivdaten, keine historischen Änderungen und kein Merge.

- GitHub-Schnelltests 49111586946 erfolgreich: 968 Python-Tests, davon 3 übersprungen; 75 isolierte JS-Prüfungen (8 + 36 + 7 + 18 + 6) erfolgreich. Joblogs 151072374262 und 151072374066 gelesen.
- Native Community-Integration 49111586937 fehlgeschlagen; Joblog 151072374039: 1 failed, 0 error(s) of 344 tests. TestMaterialControl.test_matrix_technical_bulk_quantity_and_price_keep_exact_scope, Zeile 1941: Domain-ID-Reihenfolge [298, 296] statt [296, 298]. Die ID-Menge war identisch; dies ist kein Beleg für falsche Materialzuordnung oder fehlgeschlagene Buchung. Die nachfolgenden Assertions dieses Tests liefen nicht, ebenso fehlen neue separate PostgreSQL-/Mindestbestands-/Aggregationsproben dieses Laufs.
- Chromium/Playwright startete tatsächlich; Odoo.sh-Navigation mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine authentifizierte Sitzung, Build-ID oder Logs abrufbar. Lokale Odoo-/PostgreSQL-Runtime fehlt.

## Korrektur

Der gemeinsame native technische Action-Builder sortiert die IDs des exakten, bereits schreibgeprüften Recordsets vor der Domain-Erzeugung. Kein zusätzliches Filterkriterium, keine Aufweichung der Rechte, keine Änderung der Materialmenge oder Buchungslogik. Dieselbe Regel gilt für mehrfache Zuordnungen eines einzelnen Verteilers und technische Sammelauswahl. Der native Test erwartet sortierte IDs, prüft zusätzlich die tatsächlich durch die Domain gefundenen Datensätze und wiederholt den Action-Builder mit umgekehrter Recordset-Reihenfolge. Die bestehenden Assertions für tatsächliche Mengen, EK, Audit, Revision und Angebotsbasis bleiben vollständig erhalten.

Lokal den tatsächlichen Methodenkörper aus dem SHA-gebunden gelesenen Quelltext in isoliertem Fragment rekonstruiert und Python-Syntax geprüft; 5 Tests mit Ersatzobjekten erfolgreich, davor zwei Testmethoden mit insgesamt sechs fehlgeschlagenen Assertions/Subtests. Tests sind als neue isolierte Regression im Repository enthalten. Keine native Abnahme des Kandidaten vor Veröffentlichung behauptet; bestehende GitHub-Integration muss für diesen neuen SHA laufen. GUI- und Rollenabnahme offen.

Kein Sammelaustausch von Artikelidentitäten, keine native Aggregation, keine verbindliche revisionsübergreifende Rechnungsstellung. Die vorherige bekannte Aggregationsdiagnose (7 statt 3) ist weiterhin nicht als behoben nachgewiesen. Nächster Schritt: vollständige native Matrix-Regression auswerten, danach kontrollierter Artikelaustausch bzw. Bestellaggregation mit Mehrfachallokationen.
