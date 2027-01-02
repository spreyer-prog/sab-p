# Nativer Reservierungszyklus – 19.0.5.167.0

Stand 09.12.2026; Ausgangs-HEAD `428a8bbd0f6ce87c106cf5edfbb39694d14179d4`. Ausschließlich Entwicklungsbranch.

## Paket
- Die rein lesende Reservierungszuordnung akzeptiert nun exakte Fraction-Mengen und liefert bei Nullmengen keine scheinbare Bedarfsreservierung. Negative Mengen und ungültige Identitäten bleiben unzulässig.
- Zwei neue isolierte Regressionen, zusammen mit den bisherigen sieben Tests lokal 9/9 bestanden. Ausgangsblobs lokal abgeglichen: 525daad80e9bdf356cd86809c780901e7a61faa3 und b29dd4efbe3350d3d0c446ea95b05d99fcc9428e. Python-Compileall für die beiden geänderten isolierten Python-Dateien und AST-Syntax der neuen Odoo-Testmethode erfolgreich.
- Neue echte Odoo-Testmethode in der bereits durch CI ausgewählten Klasse TestSabStandardPurchaseBridge: sechs Stück aus nativem Wareneingang; vier Stück bedarfsbezogen reservieren; weiterer nativer Bedarf von vier Stück kann zunächst nur zwei reservieren; erste Bewegung stornieren, zweite neu zuweisen, zweite stornieren. Nach jeder Phase Quant-Bestand, Reservierung, freie Menge, native Bedarfszuordnung und unveränderten SAB-P-Reservierungsledger prüfen. Keine echten Produktivdaten. Die Testmethode verwendet privilegierte Testfixtures; kein Nachweis für Record Rules oder echte gleichzeitige Transaktionen.

## Nachweis und Grenze
Beide GitHub-Workflows des Ausgangscommits erfolgreich:
https://github.com/spreyer-prog/sab-p/actions/runs/48357449001
https://github.com/spreyer-prog/sab-p/actions/runs/48357449087
Der kombinierte GitHub-Commitstatus enthält keine Odoo.sh-Meldung. In dieser Arbeitsumgebung sind weder Docker noch Odoo verfügbar; kein authentifizierter Odoo.sh-Zugang. Die neue Odoo-Testmethode ist lokal nur syntaktisch geprüft, der Community-Lauf für das neue Paket muss den tatsächlichen Ablauf erst bestätigen.

Keine Änderung an Bestellerzeugung, Lagerbuchungen, Angebotsbasis, Freigaben, Datenmigration oder Produktivdaten. Die Diagnose ist weiterhin nicht operativ aktiv. Gleiche native und interne Reservierungsmengen belegen keine Identität der Ledger-Ereignisse. Nächste Schritte: Ergebnis der neuen ORM-Regression auswerten, geschützte explizite Lagerzuordnung für ungebundene Bedarfe entwickeln und unter gemeinsamen Sperren validieren; Los/Paket, Mehrlager, Record Rules und Paralleltransaktionen separat nachweisen.
