# 19.0.5.178.93 – Integritätsprüfung der Bestellbezüge in beiden Materialmatrizen

14.12.2026. Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand.
Ausgang: ba7fd626cb6e9af9dd553217780cac6bd22ddc4a (178.92). GitHub-Schnelltests 49259353329 und Community 49259353343 abgeschlossen/success.
Gelesene Logs: 1101 isolierte Python-Prüfungen (6 übersprungen), 360 native Odoo-Tests, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben PASS.
Die separate native Projektaggregationsprobe (Job 151549091540) ergibt ausdrücklich weiterhin 7 statt 3. Keine Aggregationsabnahme.

## Reproduzierter Fehler und Korrektur

Der gemeinsame Live-Datenresolver der Auftrags- und Beschaffungspaketmatrix hat bei einem aktiven, inkonsistenten nativen Bestellbezug die Bestellnummer, den Liefertermin und eine möglicherweise falsche Null-Fehlmenge als gültig ausgegeben. Der isolierte Test mit synthetischen Datensätzen reproduziert dies für einen fremden Bedarf, falschen Artikel, eine Textzeile und inkompatible Einheit.

Vor Übernahme eines aktiven Bestellbezugs werden nun Rückverknüpfung, exakte Artikelvariante, Zeilentyp und die vorhandene Referenzeinheitenprüfung ausgewertet. Fehlerhafte Bezüge ergeben einen ausdrücklich unvollständigen Bestellbezug und unbekannte Fehlmenge; unabhängig gültige Bestellungen bleiben sichtbar. Kein sudo, keine neue Zuordnungslogik, keine Buchung oder Datenkorrektur. Stornierte Bestellungen bleiben ausgeschlossen. Die beiden Matrix-Computes beobachten zusätzlich die relevanten Bezüge und Einheitenfelder. Excel übernimmt die gleichen Live-Tabellen.

## Nachweis und Grenzen

Lokal in isoliertem Arbeitsstand mit originalem Quelltext des Resolvers und kopierten unveränderten Materialschlüssel-/Zahlfunktionen: 7/7 neue isolierte Prüfungen bestanden, auf Ausgangscode vier Fehlschläge. Syntax der lokalen Kandidatendateien geprüft. Native bestehende Regression mit zwei echten synthetischen Bestellungen um injizierte Einheiteninkonsistenz in beiden Matrixpfaden erweitert; keine Änderung persistierter Bestellungen. Neue native CI und Odoo.sh/GUI noch nicht nachgewiesen. Der authentifizierte Odoo.sh-Browser ist in diesem Lauf nicht verfügbar; GitHub-Commitstatus enthält keinen Odoo.sh-Status. Kein Zugriff auf Produktivdaten. Die native 7-zu-3-Aggregation und revisionsübergreifende Fakturierung bleiben offen; dieses Paket ändert deren Semantik nicht.
