# Expliziter Lager-Geltungsbereich für ungebundene Materialbedarfe – 19.0.5.162.0

Stand 09.12.2026, Ausgangscommit 5647cbeb06055fb6e95395f8f8b220d816f74120, ausschließlich Entwicklungsbranch `agent/leitfaden-gesamtstand`.

Während der isolierten Prüfung wurde das unabhängige Lieferanten-UI-Paket
`19.0.5.161.0` auf `5b08c87ef3001c92375ad78a4f2129845c28be9b` veröffentlicht. Die Planerbasis und
die vorhandene Odoo-Testdatei sind anhand identischer Git-Blobs abgeglichen.
Die Vorprüfung und Tests wurden unverändert auf den neuen Stand übernommen;
Manifest, Roadmap und Abnahmedokumentation wurden aus dem neuen HEAD ergänzt.
Die Lieferanten-UI bleibt vollständig erhalten.

Die neue rein lesende Funktion `resolve_unbound_requirement_scope` prüft einen
ausdrücklich übergebenen Lagerdatensatz für einen offenen, nicht optionalen
und zur Beschaffung freigegebenen Bedarf. Die Firma stammt aus dem Kundenauftrag,
nicht aus env.company. Keine automatische Auswahl des ersten Lagers; die
aktive direkte Eingangsart, Firmen-/Lagerzuordnung, interne Ziellocation und
Produktvariante müssen übereinstimmen. Fehlende und mehrstufige Lieferwege,
unbekannte Einheiten, widersprüchliche Einheiten und fehlende Leserechte werden
abgewiesen. Bereits verknüpfte Bestellpositionen (auch stornierte) und sichtbare
Lagerbewegungen werden nicht nachträglich einem Lager zugeordnet. Die geprüfte
Menge ist der Gesamtbedarf, nicht der Fehlbestand oder die Bestellmenge.
Das Ergebnis enthält Firma, Lager, Produkt, Referenzeinheit, Bedarfs-ID und
Eingangsvorgangsart. Es wird noch nicht persistent gespeichert oder im
Bestell-/Reservierungsweg verwendet.

## Präzisierung der Einheitendiagnose

Die bestehende native Bestellerzeugung übernimmt die Bestellmenge direkt in
die Produkteinheit. Der bestehende Validierungspfad
`sab_odoo_uom_validation.py` verlangt jedoch bereits dieselbe Odoo-Einheit für
Bedarf, Lieferantenartikel und Bestellprodukt; `sab_odoo_uom_19_compat.py` legt
die alte Bestelleinheit als Alias der Produkteinheit an. Eine tatsächlich
falsch umgerechnete Menge ist damit im normalen geprüften Pfad nicht
nachgewiesen. Diese Schutzprüfung darf nicht ungeprüft durch eine
Umrechnung ersetzt werden. Die neue Vorprüfung akzeptiert zunächst nur
Stück, Meter und Kilogramm bei identischer kanonischer Produkteinheit.

## Nachweis und Grenze

Ausgangscommit: [isolierte CI](https://github.com/spreyer-prog/sab-p/actions/runs/48297981495)
und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48297981688)
erfolgreich; GitHub meldet keine Odoo.sh-Statusmeldung. Der parallel
veröffentlichte Bericht in BUILD_STATUS.md dokumentiert den Odoo.sh-Build
43649746 für die Ausgangs-SHA mit 514 Tests, 0 Fehlern und Status Warning.
Dieser Lauf konnte die Logdatei nicht selbst öffnen. Die Schnelltests des
neuen Ausgangs-HEAD 5b08c87ef3001c92375ad78a4f2129845c28be9b sind erfolgreich; die zugehörige
Community-Integration lief beim Abgleich noch. Keine authentifizierte
Odoo.sh-Sitzung und keine lokale Odoo-Datenbank in diesem Lauf verfügbar.
Neun isolierte Regressionstests mit ORM-Doubles und Python-Syntaxprüfung der
neuen Dateien bestanden. Lokale Planerbasis durch Git-Blob
860d6ec6e9fb931e0768d175c9922f1a6e6d2dfe verifiziert. Neue Dateiblobs:
f6ec0f0ae635b233385b380eda1f9306e34ba7ee,
b22219c81f2d84a0bedf23f36fa1c6a9309e974f.
Zusätzlicher Odoo-Regressionstest im bestehenden TestSabStandardPurchaseBridge
syntaktisch als Methodenauszug geprüft; Ausführung im neuen Community-Lauf offen.

Vor der persistenten Zuordnung ist insbesondere die historische SAB-P-
Reservierung ohne eindeutiges Lager zu klären. Sichtbare Historie ist nicht
gleich vollständige Historie; Record Rules, implizite Änderungen und konkurrierende
Transaktionen benötigen eine vollständige serverseitige Vorprüfung und gemeinsame
Sperren. Der Resolver ist keine Bestellfreigabe. Danach explizite, geschützte
Lagerzuordnung für noch ungebundene Bedarfe, Abgleich mit Reservierung,
einheitlicher Geltungsbereich von Lager und Bestellung sowie Abnahmetests.
Keine Migration bestehender Bedarfe, keine Änderung an Angebots-EK,
Technik-/Bestellfreigaben, Produktivdaten oder Bestellhistorie.
