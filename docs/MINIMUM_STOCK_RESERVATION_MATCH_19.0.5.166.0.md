# Native Reservierungszuordnung – 19.0.5.166.0

09.12.2026; Ausgangs-HEAD 0962cc2499a0590cb6678d41a5b8ef274a7d243b; ausschließlich agent/leitfaden-gesamtstand.

Rein lesender Abgleich von stock.quant.reserved_quantity mit aktiven
stock.move.line.quantity_product_uom je expliziter Firma, Lager, Produkt
und Referenzeinheit. Quants und Bewegungszeilen müssen nach Lagerort, Los
und Quellpaket exakt übereinstimmen. Doppelte Identitäten, ungültige Mengen,
widersprüchliche Firmen-/Produktzuordnungen werden abgewiesen.
Fremdeigentum, Entwurf, erledigte und stornierte Bewegungen werden nicht
angerechnet; die native _should_bypass_reservation-Prüfung wird verwendet.
Eine einzige Abweichung unterdrückt die gesamte bedarfsbezogene Zuordnung.
Die nicht bedarfsgebundene Menge ist dann nur Rohdiagnose, keine
bestätigte Reservierung. Ein gleich großer Gesamtwert über andere Lose
oder Pakete gilt ausdrücklich nicht als Beleg.

Odoo-19-Felder und Methodensignatur wurden anhand des Upstream-Quellcodes
stock_move_line.py / stock_move.py geprüft. Sieben isolierte Tests der
reinen Abgleichslogik und Python-Syntax beider neuer Dateien bestanden.
Der ORM-Adapter selbst wurde nicht in einer Odoo-Datenbank ausgeführt.
Keine neue ORM-Aktion, keine Migration, keine Änderung von Lagerbuchungen,
Bestellungen, Angebots-/Technikreferenzen oder Freigaben.

Die Bedarfszuordnung einer nativen Bewegung ist noch kein Beweis, dass sie
eine bestimmte interne SAB-P-Reservierung spiegelt. Historische Ledger-
Zeilen ohne eindeutiges Lager, vollständige Sicht unter Record Rules,
native Rundung, parallele Änderungen, Mehrstufenwege und tatsächliche
Reservierungs-/Freigabezyklen bleiben zu prüfen. Keine doppelte Subtraktion
und keine operative Verwendung dieser Diagnose ohne diese Nachweise.

Ausgangsversion 165.0: beide GitHub-Workflows erfolgreich:
https://github.com/spreyer-prog/sab-p/actions/runs/48343486296
https://github.com/spreyer-prog/sab-p/actions/runs/48343486288
GitHub meldet keinen Odoo.sh-Status. Kein authentifizierter Odoo.sh-Zugang,
lokal keine Odoo-/PostgreSQL-Laufzeit. Neue Git-Blobs aus lokalem Test:
525daad80e9bdf356cd86809c780901e7a61faa3,
b29dd4efbe3350d3d0c446ea95b05d99fcc9428e.

Nächster Schritt: echte Odoo-Regression der nativen Zuordnung bei
Reservieren/Entreservieren, Teilmengen und Losen, anschließend eindeutig
persistierte Lagerzuordnung und transaktionsgesicherter Ledger-Abgleich.
