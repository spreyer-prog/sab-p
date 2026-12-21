# Native GUI-Abnahme der ausklappbaren Formularhistorie – 21.12.2026

Ausgang: `b9fb9eb3534c4d68e39f8fcefac6dfb38866fbc2`, Modulversion 19.0.5.178.246 unverändert.
Nur Entwicklungsbranch `agent/leitfaden-gesamtstand`.

## Umfang

Der vorhandene native Community-Browsertest der Materialmatrix erhält eine eigenständige Prüfung der bereits implementierten Formularhistorie (Benutzerpunkt 1). Keine Änderung am Formularcompiler, CSS, Geschäftsmodell, Mailversand, Lager oder Buchhaltung. Die bestehende CI wird weiterverwendet, keine neue Automation.

In der isolierten Testdatenbank sab_ci werden ausschließlich synthetische interne Notizen für das vorhandene Musterprojekt und seinen Musterauftrag angelegt. Der vorhandene technische Benutzer ohne Systemadministratorrechte muss beide Formulare öffnen können. Der Test verlangt genau einen standardmäßig eingeklappten Historienbereich, keinen sichtbaren rechten nativen Chatter, nach dem Öffnen die tatsächlich gespeicherte Notiz und beide nativen Nachrichten-/Notiz-Schaltflächen, Lage unterhalb des Formulars über dessen Breite, danach erneutes Einklappen. Screenshots werden im bestehenden CI-Nachweisordner erzeugt. Es wird kein Nachrichten-/Versandbutton betätigt. Kein Zugriff auf Produktivdaten.

## Tatsächlicher Nachweis dieses Pakets

* Ausgangs-Schnelltests: 50862948866 completed/success, Logs: 2.061 Python-Tests OK, 21 JavaScript-Tests bestanden. Für genau diesen Ausgangscommit ist kein neuer Community-Lauf registriert; letzter Modellcode-Community-Lauf 50852079077.
* Der neue isolierte Playwright-Helfer wurde lokal mit Chromium 144, synthetischem DOM und einem fehlenden-Notiz-Negativkontrollfall ausgeführt: positiver Fall bestanden, Negativfall erwartungsgemäß abgewiesen. Python-Syntax des Helfers bestanden; Git-Blob `4c75e6837ac35d876105d499979f348f8f51ec06`.
* Die native neue GUI-Prüfung wurde in diesem Lauf noch nicht ausgeführt. Eine Community-Prüfung mit einem Benutzer und zwei Formularen wäre kein Nachweis für sämtliche SAB-P-Formulare oder Enterprise-Rollen. Die übrigen bisherigen nativen Matrix-Prüfungen werden unverändert nach dem neuen Test ausgeführt.
* GitHub-API verfügbar; direkter Git-Checkout und Odoo.sh-DNS nicht verfügbar. Playwright/Chromium tatsächlich gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log erreichbar. Keine lokale Odoo-/PostgreSQL-Laufzeit.
* Die bestehende Singleton-Materialallokation wurde erneut im Code bestätigt. Alle drei zuletzt nachgewiesenen Aggregationsdefizite bleiben offen; dieses GUI-Paket ist ausdrücklich kein Aggregationsfortschritt und keine neue operative Geschäftsfunktion.

Nächster Schritt: tatsächliche neue Community-GUI-Ergebnisse samt Screenshots prüfen; Bestellaggregation nur als zusammenhängenden Umbau der Materialherkunft, Bestellerzeugung, Lagerbewegungen und Validierung integrieren. Keine historischen Daten umschreiben.
