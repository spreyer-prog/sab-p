# Wareneingangskorrektur: native Dialog-ACL – 19.0.5.178.152

17.12.2026, Ausgangs-SHA `66728e643054573e03b8431fc725cb4943c0ac56`, ausschließlich agent/leitfaden-gesamtstand.

## Tatsächlicher CI-Fehler und Änderung

[Schnelltests .151](https://github.com/spreyer-prog/sab-p/actions/runs/49927046840) abgeschlossen/success; Python-Job 153880510483: 1454 Tests, OK, ohne Skip; JavaScript und Syntax erfolgreich. [Community .151](https://github.com/spreyer-prog/sab-p/actions/runs/49927046726) failure, Job 153880509890: 0 failed, 1 error(s) of 391 tests. Die native Regression test_receipt_correction_native_booking_and_automatic_reopening erreicht die Gegenbuchung und die Wiederherstellung innerhalb des Savepoints, scheitert anschließend bei wizard.unlink() (AccessError: stock.return.picking, UID 44 hat keine Unlink-ACL). Der Savepoint rollt die Aktion zurück; kein erfolgreicher Abschlussnachweis. Nachgelagerte PostgreSQL-, Mindestbestands- und Aggregationsdiagnosen dieses Laufs nicht erreicht.

Die vorhandene Buchungsaktion prüft den eigenen, noch existierenden Korrekturdialog vor jeder Buchung und erneut nach den bestehenden Bestell-/Bewegungssperren. Ausschließlich der private abschließende Löschpfad darf den einen eigenen transienten Dialog nach Prüfung des tatsächlich gebuchten, lesbaren, eindeutig verknüpften Korrekturbelegs mit eigenem Audit mittels sudo entfernen. Keine Erweiterung nativer ACLs, keine Erhöhung der Rechte für Bestellungen, Lagerbewegungen, Rechnungen, Audit oder fremde Dialoge. Der vorhandene Savepoint bleibt unverändert. Ein erneuter Aufruf desselben verbrauchten Dialogs wird ausdrücklich abgewiesen.

## Nachweise und Grenzen

Lokal sechs isolierte Prüfungen der Kandidatenmethoden mit Testdoppeln bestanden: fehlende native Unlink-ACL, erfolgreiche eng begrenzte Dialogbereinigung, Wiederholung, fremder Ersteller, fehlendes Schreib-/Leserecht und falsche oder ungebuchte Gegenbewegung. Syntax der rekonstruierten Methodenausschnitte und Testdatei geprüft; kein vollständiger lokaler Odoo-Checkout oder native Laufzeit. Native Regression erweitert: normale Unlink-ACL bleibt gesperrt, verarbeiteter Dialog nicht erneut buchbar, keine weiteren Pickings oder Mengenänderungen. Neue CI separat prüfen.

GitHub-API verfügbar; direkter Git-/Odoo.sh-DNS fehlgeschlagen, Chromium 144 tatsächlich gestartet, Branch-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log; Commitstatus des Ausgangs-SHA enthält keine Odoo.sh-Prüfung. PR #1 unangetastet. Keine historischen/produktiven Daten geändert, kein Merge/Force-Push.

Nächster Schritt: tatsächliche native Korrekturregression einschließlich zweiter Gegenbuchung auswerten. Bestellaggregation (letzter nachgewiesener Stand 7 statt 3 und 2 statt 1), Mehrfachallokation, Revisionsabrechnung, vollständige Matrix- und Enterprise-/GUI-Abnahme bleiben offen. Keine vollständige Abnahme.
