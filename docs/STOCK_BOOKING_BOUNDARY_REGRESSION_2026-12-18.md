# Regression der Buchungsgrenze – 18.12.2026

Ausgang: `f1a2b7e5fb5d8e1352f30da75cae36667f131f80`, Modulversion `19.0.5.178.180`, ausschließlich `agent/leitfaden-gesamtstand`.
[Schnelltests 50271191201](https://github.com/spreyer-prog/sab-p/actions/runs/50271191201)
abgeschlossen/failure: 1621 Python-Tests, zwei Errors im isolierten
`test_stock_booking_boundary` (NameError: _bind_missing_direct_return_line).
JavaScript-Job erfolgreich. [Community 50271191223](https://github.com/spreyer-prog/sab-p/actions/runs/50271191223)
abgeschlossen/success: tatsächlich gelesener Log 0 failed, 0 error(s) of 407
regulären Tests, zusätzlich 2 Mindestbestandsprüfungen erfolgreich.
Die getrennten Diagnosen bleiben ausdrücklich KNOWN_FAIL_7_INSTEAD_OF_3 und
KNOWN_FAIL_2_INSTEAD_OF_1. Ein erfolgreicher Workflow ist keine Abnahme dieser Diagnosen.

## Korrektur und Nachweis

Der ältere isolierte AST-Finalizer-Test enthielt keinen Testdouble für den
neu eingebundenen Binder. Lokal wurden beide NameErrors mit unveränderten,
per Git-Blob identifizierten Dateien reproduziert (8 Tests, 2 Errors).
Die Fixture prüft jetzt die Übergabe der geprüften Identität, die richtige
Picking-Zugehörigkeit, Reihenfolge vor nativer Buchung sowie Ausschluss alter
und stornierter Bewegungen. Die tatsächliche Binder-Implementierung bleibt
unverändert und wird durch die separate Regression test_direct_return_purchase_link
geprüft; die native Regression des Ausgangscommits ist erfolgreich.
Die korrigierten acht lokalen Tests und Python-Syntaxprüfung bestanden.
Geprüfter Testblob: a69ca24271472be5f8ddc191a4f65169b33a7c7d.
Kein Modellcode oder Modulversionswechsel; Kandidaten-CI separat nachweisen.

## Restumfang

Die Bestellerzeugung in sab_odoo_purchase_bridge_runtime.py (action_create_standard_purchase_orders)
erzeugt weiter eine Bestellposition je Bedarf. sab_purchase_material_allocation.py
verwendet _sab_create_singletons/_sab_sync_singletons und liefert einen einzelnen
Bedarf über _sab_requirement_for_new_stock_move. Die native Materialvalidierung
und die bedarfsspezifischen Bewegungen müssen als zusammenhängender Umbau
mehrere persistente Zuordnungen je Bestellposition unterstützen. Nicht durch
bloßes Entfernen der 1:1-Prüfung oder PDF-Gruppierung ersetzen.
Revisionsübergreifende Nachtragsabrechnung und Enterprise-Gesamtabnahme offen.

GitHub-API verfügbar; lokaler isolierter dateibasierter Arbeitsstand, kein
vollständiger Git-Checkout (DNS-Auflösung fehlgeschlagen). Chromium 144 gestartet,
Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung,
Build-ID, Enterprise-Logs oder lokale Odoo-Laufzeit. Kein Produktivzugriff,
keine historischen Buchungsänderungen, kein Merge. Offener Odoo.sh-PR unverändert.
