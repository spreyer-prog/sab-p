# Native Abschlagsentwurf-Bereinigung – 19.12.2026

Ausgang: `be839c85381764f0b7e977a29393db5cba9e36ab`, Modul 19.0.5.178.197. Ausschließlich agent/leitfaden-gesamtstand.

## Tatsächlich beobachteter roter Build

[Schnelltests 50451430637](https://github.com/spreyer-prog/sab-p/actions/runs/50451430637) success, [Community 50451430677](https://github.com/spreyer-prog/sab-p/actions/runs/50451430677) failure. Gelesener Community-Job 155670237307: 0 failed, 1 error(s) of 420 tests. Test TestSabStandardPurchaseBridge.test_purchase_ntg_pending_blocks_native_final_post: draft_advance.unlink() gelangt über Odoo 19 sale/models/account_move.py zur Entfernung der verwaisten Abschlagszeilen. Die neue Vertragspositionssperre erlaubt die abgeleiteten Zeilen im privaten Scope, aber der Buchhaltungsbenutzer (uid 47) besitzt keine native sale.order.line-Unlink-ACL. Die übrigen Community-Szenarien nach diesem Installationsschritt wurden nicht erneut nachgewiesen. Die tatsächliche Odoo-19-Upstream-Methode wurde zusätzlich gelesen.

## Operative Korrektur

Vor dem Eröffnen des privaten Unlink-Scopes bleibt die native Löschberechtigung auf account.move zwingend. Der Scope enthält ausschließlich verknüpfte technische Abschlagszeilen freigegebener SAB-Aufträge, deren sämtliche Rechnungszeilen zu den ausgewählten, noch nie gebuchten Kundenrechnungsentwürfen gehören. Die Rechnung selbst wird weiterhin mit normalen Rechten durch Odoo gelöscht. Beim nachgelagerten nativen sale.order.line-Unlink wird ausschließlich die im privaten Cursor/UID/ID-gebundenen Scope enthaltene, nun nachweislich verwaiste technische Zeile gezielt mit erhöhten Rechten entfernt. Andere Zeilen bleiben in ihrer ursprünglichen Umgebung und müssen native ACLs erfüllen. Die verwaisten Zeilen werden mit voller Sicht auf ihre Verknüpfungen erneut geprüft. Savepoints schützen die gesamte Operation vor Teiländerungen. Keine pauschale ACL-Erweiterung, kein Context-Flag zur Freigabe und keine historische Datenkorrektur. Bereits einmal gebuchte Rechnungen fallen auch nach Rücksetzung auf Entwurf nicht unter den Cleanup-Scope.

## Prüfungen

Lokal: 10 isolierte Tests mit ACL-Doubles erfolgreich; sechs tatsächlich verwendete Methodenblöcke per FNV-Abgleich identisch mit lokal ausgeführtem Kandidaten; Syntaxprüfung des lokalen Kandidatenausschnitts erfolgreich. Bestehende isolierte Vertragspositionsregression erweitert, native Regression um fehlende ACL, gesperrte Direktlöschung und die technische Scope-Grenze ergänzt. Die native Kandidaten-CI muss die tatsächliche Löschung und die übrigen Szenarien erst bestätigen. Kein lokaler vollständiger Checkout oder Odoo/PostgreSQL.

GitHub-API erreichbar; direkter Git- und Odoo.sh-DNS fehlgeschlagen, Chromium headless auf der vorgegebenen Branch-URL innerhalb von 15 Sekunden ohne DOM. Kein authentifizierter Odoo.sh-Zugang, keine Build-ID/Logs; kombinierter Commitstatus des Ausgangs leer. Offener PR #1 unangetastet. Keine Änderung an main, kein Merge/Force-Push/Produktivzugriff. Bestellaggregation und vollständige revisionsübergreifende Abrechnung bleiben offen; keine Gesamtabnahme.
