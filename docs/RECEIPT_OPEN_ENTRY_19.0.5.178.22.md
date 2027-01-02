# Wareneingang buchen – offene Mengen (19.0.5.178.22)

Ausgangs-SHA `db7d65a212208c60d965c23b424e9f198af44ad7`, 11.12.2026. Abgegrenztes Bedienpaket zu Punkten 4/11. Der bereits vorhandene native Liefermengendialog wurde erweitert, nicht parallel neu entwickelt.

- Bestätigte Bestellung: direkter Button „Wareneingang buchen“ für offene Mengen; bisheriger nativer Smartbutton heißt „Wareneingänge öffnen“ und bleibt für Sonderfälle. Übersicht aller Bestellpositionen unverändert.
- Nur tatsächlich offene Bestellzeilen werden als Eingabezeilen angelegt. Alle Zeilen, auch abgeschlossene, bleiben im serverseitigen Ausgangssnapshot und in den Nachbedingungen. Eine eingeschleuste abgeschlossene Zeile oder eine fehlende offene Zeile wird zurückgewiesen.
- Restmenge vorbelegt; Liefermenge frei reduzierbar bis 0. Bestellt, bereits erhalten (netto), offene Menge und jetzt geliefert ausdrücklich beschriftet. „Alle offenen Mengen wiederherstellen“ ändert nur den transienten Dialog; Bestätigung und Stale-Snapshot-Prüfung, keine Lagerbuchung.
- Berechneter Dialogstatus unterscheidet Voll-/Teilbuchung und ungültige Eingaben. Zwei eigene Buchungsaktionen prüfen den tatsächlichen Status erneut nach den bisherigen Sperren; kein Vertrauen in die UI. Überlieferungsbestätigung, Rollenprüfung, bestehende native Restmengen-/Lager-/Rechnungskontrollen bleiben erhalten.
- Native Regressionen erweitert: dreimal buchen, vollständig gelieferte Artikel verschwinden, alte Dialoge, manipulierte Zeilen, falsche Buchungsart, Nullmenge, Wiederherstellung und bestätigte Überlieferung. Keine historischen/produktiven Datensätze verändert.

Lokaler isolierter Test: sieben neue Prüfmethoden der aus dem Kandidaten übernommenen Mengenfunktionen erfolgreich, Syntax der isolierten Testdatei und Funktionen geprüft. Kein lokal installiertes Odoo. Native GitHub-CI und wirkliche Onchange-/Browserabnahme der neuen SHA ausstehend. Die vorherige SHA 178.21: beide Actions success, gelesenes Community-Log 284 Tests ohne Fehler, 5 PostgreSQL-Tests, getrennte Diagnosen weiterhin 7 statt 3 Bestellzeilen und 20 statt 15 Mindestbestandsauffüllung. Diese Ergebnisse gelten nicht für die neue SHA.

Direktes Git und curl zu Odoo.sh scheitern an DNS; Chromium per Playwright gestartet, Seitenaufruf des bekannten Branch-Einstiegs endet mit ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung/Logs/Build-ID dieses Laufs. Isolierter SHA-basierter GitHub-API-Arbeitsbaum, keine andere Branchänderung.

Offen: tatsächliche Odoo-View-/Onchange-Abnahme, Ausblenden einzelner Zeilen mit eigener Undo-Historie (Nullsetzung bleibt verfügbar), native Button-Ausblendung, automatische Korrektur/Gegenbuchung, Sonderlagerwege, Bestellaggregation, Mindestbestand und übrige Benutzerpunkte. Kein Abnahmenachweis.
