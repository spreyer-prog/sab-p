# Korrektur der Odoo-19-Reservierungszyklus-Testfixture – 19.0.5.167.1

Stand 09.12.2026, Ausgangs-HEAD `d3a79bd0846a10329c7b1e59b77ed1a132dfc980`. Nur Entwicklungsbranch.

Der Community-Lauf 48369351651 ist fehlgeschlagen. Job 148536989557 meldet
`ValueError: Invalid field 'name' in 'stock.move'` in
`TestSabStandardPurchaseBridge.test_native_quant_reservation_assignment_and_release`
beim ersten Anlegen einer Testbewegung. Abschluss: 0 failed, 1 error(s) of
228 tests. Der Fehler liegt vor den eigentlichen Reservierungsprüfungen.
Der Odoo-19-kompatible Kommissionierungspfad in sab_odoo_stock_destination_fix.py
legt Bewegungen bereits ohne dieses Feld an. Die neue Testfixture wird daran
angepasst: Legacy-Feld entfernen, keine Produktionslogik ändern, alle fünf
Zustandsprüfungen einschließlich Legacy-Ledger-Gleichheit erhalten.

## Prüfung und Grenzen

- [Schnelltests Ausgangs-SHA](https://github.com/spreyer-prog/sab-p/actions/runs/48369351484): erfolgreich.
- [Community-Ausgangs-SHA](https://github.com/spreyer-prog/sab-p/actions/runs/48369351651): fehlgeschlagen, Log direkt geprüft.
- Lokal neun unveränderte isolierte Reservierungsabgleichstests bestanden;
  beide geprüften Dateien stimmen mit den Git-Blobs
  b8c1968d52ec411c3e9101e9d18621d7e5707e29 und
  411ce00bd4e5447dc4ea4552f43bb82b345f99a7 überein.
- Python compileall der lokalen zwei Dateien und des korrigierten Methodenauszugs,
  AST-Prüfung der sieben Fixture-Felder und fünf Zustandsprüfungen erfolgreich.
- Keine lokale Odoo-Installation oder Docker; keine authentifizierte Odoo.sh-
  Sitzung. Der kombinierte GitHub-Status der Ausgangs-SHA enthält keine
  Odoo.sh-Meldung. Der neue Community-Lauf muss die Korrektur bestätigen.

Keine persistente Lagerzuordnung, keine operative Bestell-/Reservierungsänderung,
keine Migration und keine Produktivdaten. Der Reservierungszyklus ist weiterhin
nicht abgenommen. Erst den neuen Testlauf prüfen, dann geschützte Lagerzuordnung
und gemeinsame transaktionssichere Disposition weiterentwickeln.
