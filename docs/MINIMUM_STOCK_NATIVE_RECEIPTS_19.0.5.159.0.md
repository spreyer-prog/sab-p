# Mindestbestand – offene native Wareneingänge (19.0.5.159.0)

Stand 09.12.2026, Ausgangscommit 42f9eef6f51575addc65e05b6af0bb29f8647197, nur agent/leitfaden-gesamtstand.

Die vorherige isolierte Planung braucht zuverlässige reale Eingangsgrößen. Für
einstufige Wareneingänge liest der neue private Adapter
`read_confirmed_native_receipts(warehouse, product)` die offenen
`stock.move`-Datensätze bestätigter nativer Bestellungen. Identität ist die
Lagerbewegung, nicht die Bestellposition oder der Lieferschein. Der Adapter
verwendet deren Sollmenge in Referenzeinheit mit rationaler Umrechnung ohne
Einzelrundung. Teilwareneingänge zählen nach dem tatsächlichen Backorder; eine
Retourenbuchung oder niedrige qty_received allein erzeugt keinen neuen
Zugang. Entwürfe sind keine physischen Zugänge.

Die Suche ist nach expliziter Firma, nativer Produktvariante und firmen-
eigenen internen Lagerorten unter lot_stock_id begrenzt. Firma und Lagerweg
werden nach dem Lesen geprüft. Mehrstufige Wege und aktive verkettete
Bewegungen sind nicht unterstützt; sie dürfen nicht als freie Zugänge
umgedeutet werden. Es gibt keinen pauschalen sudo-Aufruf, keine Änderung an
Reservierungen, Bestellung, Stammdaten, Bestellhistorie oder Artikelampel.

Der Adapter wird **noch nicht im operativen Bestellvorgang aufgerufen**. Die
Vollständigkeit der Suche unter Record Rules ist nicht nachgewiesen; keine
implizite Aufwertung von Sichtbarkeit zu einer Bestellberechtigung. Der
spätere vollständige Server-Snapshot muss sämtliche relevanten Bedarfe,
Lagerorte und Zugänge erfassen, einschließlich unbestätigter RFQs als
gesonderte Bestellbindungen, Legacy-Spiegel und Mehrstufenwege. Vor der
Bestellerzeugung sind gemeinsame Bereichssperre und erneute Berechnung
erforderlich. Die vorhandene operative Mindestbestandslücke ist noch offen.

## Prüfung und Nachweisgrenze

Ausgangscommit: [isolierte CI](https://github.com/spreyer-prog/sab-p/actions/runs/48278064072)
und [Odoo Community](https://github.com/spreyer-prog/sab-p/actions/runs/48278063939)
erfolgreich. GitHub meldet keine separaten Odoo.sh-Commitstatus. In diesem
Lauf ist keine authentifizierte Odoo.sh-Browsersitzung oder lokale
Odoo/PostgreSQL-Instanz erreichbar.

11 isolierte Regressionstests mit ORM-Doubles und Python-Syntax beider neuer
Dateien lokal bestanden. Die Testkopie des bisherigen Planers enthält die
unveränderten vier benutzten Primitiven, nicht dessen vollständige Funktion.
Geprüfte Git-Blob-SHAs: Adapter da299fc2d4e52a13d69574757925230e74d4aaab,
Tests eecbab381aa52d0116a7a641070e2fc1b185e05c.
Der vorhandene, in Community-CI ausgewählte echte Teilwareneingangstest
erhält zusätzliche Assertions für 6 offene Stück vor Eingang, 4 nach
Teilwareneingang und 0 nach vollständiger Lieferung. Ausführung im neuen
Community-Lauf noch offen; kein Odoo.sh-Nachweis.

Nächstes Paket: explizite Lager-/Firmenzuordnung des noch unbestellten
Materialbedarfs und die gesonderte Aufnahme offener nativer Bestellentwürfe,
ohne deren Mengen als bestätigten physischen Zugang zu interpretieren.
