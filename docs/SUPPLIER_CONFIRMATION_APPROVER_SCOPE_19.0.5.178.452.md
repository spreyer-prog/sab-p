# Lieferanten-AB: getrennte Bestellfreigabe, aktuelle Vergleichswerte und Ampel

29.12.2026, Ausgang 2a648d21b8535e3b26e0c5b9913c21a8a7fd06a8, Modul 19.0.5.178.451, ausschließlich agent/leitfaden-gesamtstand.

## Operativer Befund und Korrektur

Der bestehende AB-Freigabeaufruf akzeptierte die Rolle, aber der reine Bestellfreigeber wurde beim anschließenden write der Bestellposition bzw. AB-Statusfelder durch den allgemeinen Editierschutz abgewiesen. Der nun serverintern gesetzte Kontextvariablen-Scope ist an Cursor, Benutzer, Modell, Einzel-ID und exakt die abgeleiteten Werte gebunden. Er endet auch bei Exceptions. Nur die drei AB-Änderungsfelder bzw. die drei Freigabemetadaten werden zugelassen; die bereits vorhandene systemseitige Mengenrevision nur mit erwartetem Folgewert. Keine neue ACL, keine sudo-Ausweitung, keine direkte Schreibfreigabe für Bestellfreigeber. Alle bestehenden nativen Schreibpfade, Prüfungen und Savepoints bleiben erhalten.

AB-Zeilen zeigen ursprüngliche und aktuelle Werte. Abweichungskennzeichen vergleichen mit beiden Ständen. Nur tatsächlich abweichende Werte werden übernommen: ein unveränderter Lieferkalendertag erhält seine native Uhrzeit, keine unnötigen Mengen-/Preis-Schreibvorgänge für andere Positionen. Bei tatsächlicher Mengenänderung wird die vorhandene Artikel-Gruppenfreigabe im gleichen Savepoint erneut geprüft; fehlende aktuelle Freigabe führt zum Rollback, nicht zu einem ungeprüften Bestellumfang. Die bestehende Sperre für Preisänderungen nach Wareneingang/Rechnung bleibt erhalten. Reine Bestellfreigeber können AB-Daten im Formular lesen, nicht erfassen oder frei ändern.

## Nachweise und Grenzen

Ausgangs-CI: Schnelltests 52412739214 success, Community 52412739298 success. Aus dem tatsächlich abgerufenen Job 162128557872: 631 native Tests, 0 failures/errors; alle drei Aggregationsproben, Mindestbestand, Community-Matrix-GUI einschließlich Einkauf und Lieferantenauswahl PASS. Dies gilt nur für die Ausgangs-SHA.

Lokaler isolierter Test des neuen Helfers: 11 unittest-Methoden erfolgreich, einschließlich Datum/Uhrzeit, Nullpreis, Menge, Benutzer-/Cursor-/Einzel-ID-Isolation, falscher Revisionswert und Scope-Rücksetzung bei Fehler. Git-Blob des lokal getesteten Helfers: 835ead9c9f86f262d05cec953d6312c358bc488b. Python-Syntax des Helfers und der lokalen Testdatei geprüft. Keine lokale Odoo/PostgreSQL-Laufzeit. Bestehende native Testmethoden in TestSabStandardPurchaseBridge um echte getrennte Rolle, direkten Schreibschutz, Rückkehr zur Bestellbasis, unveränderte Uhrzeit und Rollback einer roten Mengenänderung erweitert. Kandidaten-CI und aktuelle GUI/Rollenabnahme sind offen; keine Behauptung, dass die neuen nativen Regressionen bereits ausgeführt wurden.

GitHub API funktionierte. Keine offenen PRs mit diesem Entwicklungsbranch als Basis gefunden; fremde Arbeitsverzeichnisse nicht einsehbar. Direkter Git-Zugriff und Odoo.sh-DNS fehlgeschlagen, Chromium tatsächlich gestartet, kein DOM erhalten. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Serverprotokolle. Keine Produktivdaten, keine historischen Datenänderungen, kein main, kein Merge. Nächste Priorität: Kandidaten-CI einschließlich reinem Bestellfreigeber prüfen, dann operativen Durchlauf bis Auslieferung und Rechnung; Enterprise-GUI bleibt separat offen.
