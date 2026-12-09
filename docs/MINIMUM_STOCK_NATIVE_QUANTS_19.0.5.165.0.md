# Native Quant-Evidenz – 19.0.5.165.0

09.12.2026. Ausgangs-HEAD b6a12f5afaf3462b665303cf89eadf7d04492ded; ausschließlich agent/leitfaden-gesamtstand.

Der lesende Adapter erfasst die sichtbaren nativen stock.quant-Datensätze
eines ausdrücklich gewählten Lagers und einer Produktvariante. Der
Lagerortbaum ist auf interne Orte derselben Firma unterhalb lot_stock_id
begrenzt; Fremdeigentum wird nicht als eigener Bestand gewertet. Native
Reservierung, physischer Bestand und deren Differenz bleiben getrennt.
Negative Quants werden nicht je Zeile auf null gesetzt. Beispiel: +8,125
und -1,125 physisch, 2,25 und 0,75 reserviert ergeben 7 physisch, 3 reserviert
und 4 nativ frei. Archivierte Orte mit Mengen, doppelte Identitäten,
unpassende Firma/Produkt/Ort und ungültige Zahlen werden abgewiesen.

Keine Verrechnung mit SAB-P-Reservierungen: native Reservierungen können
bereits deren Gegenstück sein. Vor einer operativen Berechnung muss die
Zuordnung über konkrete Lagerbewegungen und Bedarfe verifiziert werden.
Record Rules, Lagerortüberlappung, tatsächliche Verfügbarkeit nach Los,
Paket und Route sowie parallele Bestandsänderungen müssen vor Aktivierung
geprüft werden. Negative freie Mengen sind Diagnosewerte, keine unmittelbar
verwendbaren Planer-Balance-Werte. Die Funktion ist nicht in ORM-Aktionen
oder Bestellpfade eingebunden. Keine Migration und keine Historienänderung.

## Nachweis

Ausgangsversion 164.0: beide GitHub-Workflows erfolgreich:
https://github.com/spreyer-prog/sab-p/actions/runs/48331103283
und https://github.com/spreyer-prog/sab-p/actions/runs/48331103352 .
Kein GitHub-Odoo.sh-Commitstatus. Kein authentifizierter Odoo.sh-Zugang,
lokal keine Odoo-/PostgreSQL-Laufzeit. Neun isolierte Regressionstests
mit ORM-Doubles und Python-Syntaxprüfung der neuen Dateien bestanden;
lokal wurden die unveränderten Scope- und _id-Primitiven aus dem Planer
als minimales Testabhängigkeitsmodul verwendet. Kein realer ORM-Nachweis.
Geprüfte neue Git-Blobs:
f4f70d378b1dc63e5b140d1606793173454cd18c,
5980154c63996ba4ca3360102c238a28de0dc0e4.

Nächster Schritt: echte Odoo-Quant-Regressionen mit mehreren Lagern,
Firmen, Losen und Eigentümern sowie Zuordnung nativer Reservierungen zu
SAB-P-Bedarfen; danach persistente Lagerzuordnung und transaktionssichere
Bestellplanung. Keine Änderung der Angebots-/Technikreferenz,
Ampel- oder Lieferantenauswahl.
