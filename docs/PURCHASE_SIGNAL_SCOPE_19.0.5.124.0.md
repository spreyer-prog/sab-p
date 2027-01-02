# Artikel-Ampel – aktueller Geltungsbereich 19.0.5.124.0

## Umsetzung

Die native Odoo-Bestellposition ermittelt ihren aktuellen Freigabeschlüssel ausschließlich aus den serverseitig gelesenen Daten. Firma, Bestellung, Position, Artikelvariante, Bestell- und Artikelmengeneinheit, Bestellmenge, umgerechnete Menge, Ampelregel, gelbe Höchstmenge sowie Regel-/Positionsrevision gehen in den Schlüssel ein. Normale Textpositionen werden ignoriert. Grün und Gelb bis einschließlich Höchstmenge benötigen keinen Schlüssel; Rot und Gelb oberhalb der Höchstmenge liefern den passenden Schlüssel. Fehlende Angaben, ungültige Mengen oder nicht kompatible Einheiten werden abgewiesen. Keine Client-/Context-Vorgabe für diese Werte.

Odoo 19 verwendet Einheiten mit einer Referenzhierarchie und absoluten Faktoren. Der native Code `uom.uom._compute_quantity` verwendet den Quotienten der Faktoren; er prüft in der eingesehenen 19.0-Version die gemeinsame Referenz nicht selbst. Deshalb wird diese explizit geprüft. Die Mengenrechnung verwendet Decimal statt binärer Multiplikation und vermeidet ein Abrunden periodischer Quotienten; zum Beispiel entsprechen zwei 6er-Packungen zwölf Stück. Quelle der API-Prüfung: https://github.com/odoo/odoo/blob/19.0/addons/uom/models/uom_uom.py (08.12.2026). Der Resolver verändert keine Bestell- oder Lagerdaten und wird noch nicht in Bestellaktionen aufgerufen.

## Tests und Abnahmegrenzen

- Ausgangscommit e63b06a9bb308910639db4027e01e3eef96a59b1: beide GitHub-Workflows erfolgreich; kein Odoo.sh-Commitstatus.
- Vier isolierte Rechentests lokal bestanden, drei neue Python-Dateien kompiliert und Git-Blob-SHAs mit den lokal geprüften Dateien abgeglichen.
- Drei neue Community-Datenbanktests zur Gelbgrenze, Rot-/Revisionsänderung und Textposition/ungültiger Menge sind aufgenommen; Ergebnis noch offen.
- Dies ist keine Freigabe und keine verbindliche Sperre. Vor Verwendung müssen Bestell-/Firmenrevisionen, implizite Mengenänderungen, UoM-Änderungen samt übergeordneten Einheiten und Rückänderungen gegen Wiederverwendung alter Genehmigungen abgesichert werden. Die derzeitigen Schlüssel enthalten den aktuellen Zustand, aber noch keine monotone UoM- oder Bestellfirmenrevision. Eine einheitliche Sperrreihenfolge und Aktualisierung der ORM-Caches ist erforderlich. Das geschützte persistente Antragsmodell, Benachrichtigung, UI und sämtliche Bestell-/Versandpfade bleiben offen.
- Keine Änderung an main, produktiven Daten, Bestellmengen, Angeboten oder historischen Buchungen. Kein Odoo.sh-Nachweis für diesen Stand.
