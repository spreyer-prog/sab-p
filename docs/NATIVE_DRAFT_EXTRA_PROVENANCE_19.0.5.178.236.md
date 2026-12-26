# Zusatzmaterial – Erhalt persistierter Materialherkunft

Datum: 21.12.2026. Modul 19.0.5.178.236.
Ausgang: a89742e5c15c223b520b51f1786bc19aad458ffb, ausschließlich agent/leitfaden-gesamtstand.

## Quellcodebefund und Umsetzung

Die Zusatzmaterialaktion konnte bisher vor der expliziten Konsolidierung eine nicht geprüfte Bestellzeile übernehmen oder entfernen. Die bestehende Freilager-Gruppierung unterscheidet nun zusätzlich den Status der persistierten Materialzuordnung. Altzeilen ohne persistierte Zuordnung werden nicht mit neuen getrackten Zeilen vermischt; keine automatische Nachmigration. Kompatible getrackte Lagerzeilen bleiben zusammenführbar.

Die vorhandene Aktion prüft unter der Bestellkopfsperre sämtliche bestehenden Materialidentitäten einschließlich Bedarfsbindung, vor der Anlage und nach der tatsächlichen Anlage/Konsolidierung. Ergebniszeile muss zur Bestellung gehören und eine persistierte Zuordnung tragen. Die zweite Prüfung liegt in den bestehenden Savepoints; ein Fehler lässt weder Zusatzmaterial noch Nachtragsentwurf oder Abschluss des Assistenten stehen. Das gilt für Lager, interne Projektmehrkosten und NTG.

## Nachweise

- Ausgangs-SHA: GitHub Schnelltests 50697535333 success, 1961 Python und 21 JS; Community 50697534444 success, 439 native Tests ohne Fehler, 8 PostgreSQL-Paralleltests, 4 tatsächliche ORM-Parallelszenarien, zwei Mindestbestandsfälle, Matrix-GUI erfolgreich. Separate Diagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.
- Lokal: Syntax der isolierten Quellcodefragmente und Testdatei geprüft; sechs Methodenkörperregressionen mit synthetischen Testdoppeln bestanden. Derselbe Test gegen die Ausgangsmethoden meldete zehn fehlgeschlagene Assertions/Subtests. Kein lokaler Odoo-Lauf.
- Neue native Regression: synthetisch beschädigte Zuordnung vor Konsolidierung ablehnen, nach Wiederherstellung 2+3+4 = 9 mit unveränderter Herkunft und ohne Buchung, wiederholte Übernahme, Legacy-/Neuzeile getrennt halten. SQL-Testinjektion nur in der isolierten TransactionCase-Testdatenbank. Native Kandidatenausführung noch offen.

## Grenzen

Direktes Git und Odoo.sh-DNS im lokalen Arbeitsbereich nicht verfügbar. Chromium gestartet, Navigation zur angeforderten Entwicklungsbranch-URL mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. GitHub-API verfügbar; keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Installations-/Serverprotokolle; kein lokales Odoo/PostgreSQL.

Die projektbezogene Aggregation bleibt fachlich offen: native Erzeugung pro Bedarf, persistierter Singleton-Adapter, gegenseitige Bedarfsverweise, Bewegungszuordnung und Fakturierung müssen gemeinsam auf mengenbezogene Mehrfachzuordnung umgestellt werden. Freilager-Konsolidierung ist kein Nachweis dieser Anforderung. Die revisionsübergreifende verbindliche Abrechnung und Enterprise-/Rollenabnahme sind ebenfalls offen.

Keine Änderung historischer Bestellungen, keine Produktivdaten, kein main, kein Merge. Kandidat aus festem Ausgangs-SHA erzeugt; Branch-Update nur mit erwartetem Remote-HEAD.
