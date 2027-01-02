# SAB-P 19.0.5.178.79 – Buchungsmaske für mehrere direkte Restbewegungen einer Bestellposition

Ausgang: `98d086ee11d22efac678af0258c00608096ddd87`, Version 19.0.5.178.78. GitHub-Schnelltests 49156268803 und Community-Integration 49156268799 erfolgreich. Tatsächlich gelesene Logs: 1006 Python-Tests, 3 übersprungen; 347 native Odoo-Tests ohne Fehler, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Die getrennte native Aggregationsprobe bleibt mit 7 statt 3 Bestellpositionen fehlerhaft.

## Operative Änderung

Die vorhandene Buchungsmaske wies jede offene Bestellposition mit mehr als einer nativen Restbewegung ab, auch wenn alle Bewegungen eindeutig demselben Bedarf und demselben direkten Lieferanteneingang angehören. Nun werden kompatible vorhandene Restbewegungen einer Bestellposition in der Lagereinheit exakt abgeglichen. Der Dialog bleibt bei einer Zeile pro nativer Bestellposition. Die eingegebene Lieferung wird in Mengenschritten deterministisch nach Bewegungs-ID verteilt; sämtliche Mengen werden vor Schreibzugriffen geprüft. Voll-, Teil- und Nullmengen pro Zeile sowie der bestehende explizite Übermengenweg für genau eine Bewegung bleiben erhalten. Mehrere Bewegungen mit unterschiedlichen oder nicht eindeutigen Projekt-/Bedarfszuordnungen und Überlieferung bei mehreren Bewegungen werden bewusst im Sammeldialog abgewiesen; nativen Eingang verwenden. Keine automatische neue Materialzuordnung.

Der Dialogsnapshot enthält jetzt die einzelnen Restbewegungen, Sollmengen und SAB-P-Zuordnungen; nach Sperre werden diese wie bisher erneut gelesen. Native Validierung, Mengen-/Rechnungsnachprüfung und Erhalt der offenen Restmenge bleiben aktiv. Kein Umschreiben historischer Bewegungen. Das ist operative Unterstützung bereits bestehender Mehrfachbewegungen, keine Aktivierung der noch fehlenden Bestellaggregation mehrerer Bedarfe.

## Nachweise und Grenzen

11 lokale isolierte Tests des Verteilungshelpers bestanden (Teil/Voll/Null, exakte Dezimalmengen, Übermenge, fehlende/doppelte Bewegungen, Summenerhalt). Syntaxprüfung des Helpers und der lokalen Testharness bestanden. Native Regression im bestehenden TestSabStandardPurchaseBridge ergänzt: zwei ungebuchte synthetische Bewegungen derselben Anforderung, Überlieferung abweisen, Teilmenge 3 von 6, native Restlieferung 3, keine Rechnung, Bedarf unverändert zugeordnet. Neue native CI muss separat nachgewiesen werden; kein lokales Odoo oder PostgreSQL vorhanden.

GitHub-API verfügbar; direkter Git-Checkout scheitert an DNS. Chromium/Playwright gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log verfügbar. Ausgangs-Commitstatus leer. SHA-basierte isolierte Bearbeitung, ausschließlich erlaubter Entwicklungsbranch mit erwartetem HEAD, kein Merge/Force-Push, keine Produktivdaten oder historischen Buchungen, keine neue Automation.

## Weiter offen

Mehrfachallokation unterschiedlicher Bedarfe in Bestellerzeugung, Bestellfortschritt, Lagerbewegungen/Retouren, Mindestbestand und Rechnungsabgleich; 7→3 bleibt offen. GUI- und Rollenabnahme auf aktuellem Odoo.sh-Build sowie vollständige Checklistenabnahme bleiben offen.
