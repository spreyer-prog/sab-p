# Artikel-Ampel – gemeinsamer Freigabeschlüssel v2 (19.0.5.127.0)

## Umsetzung am 08.12.2026

Ausgangs-HEAD: a8712efaf852fbe8af5afc26e8741ce33dfc0982. [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47967549411) und [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47967549383) erfolgreich. Kein Odoo.sh-Commitstatus.

Der serverseitige Resolver der nativen Bestellposition liefert nun v2 für Rot und Gelb oberhalb der Höchstmenge. Zusätzlich zu Firma, Bestellung, Position, Produkt, Menge, Artikelregel und Positionsrevision enthält der Schlüssel die Bestellrevision und die vollständigen Revisionsketten beider Mengeneinheiten einschließlich ihrer Referenzhierarchie. Gemeinsame Vorfahren müssen konsistent sein; fehlende, zyklische oder widersprüchliche Ketten werden abgewiesen. Die kanonische Speicherung trennt v1 und v2 ausdrücklich. Ein v1-Schlüssel kann keine aktuelle v2-Freigabe autorisieren. Die bisherigen v1-Hilfsfunktionen bleiben für isolierte Altformat-Tests erhalten; das zukünftige Antragsmodell darf ausschließlich einen frisch ermittelten v2-Schlüssel verwenden.

## Prüfung und Grenzen

- Fünf neue isolierte unittest-Methoden bestanden (inklusive Ablehnung alter Schlüssel, Rückänderungen, ungültige Ketten und Rollenprüfung). Fünf betroffene Python-Quelldateien kompiliert; alle fünf Git-Blob-SHAs mit den lokal geprüften Dateien abgeglichen.
- Zwei weitere Odoo-Transaktionstests in der bereits ausgewählten Klasse TestPurchaseSignalScope: vollständiger v2-Schlüssel und Rückänderung eines übergeordneten Umrechnungsfaktors. Der bestehende CI-Logprüfer verlangt automatisch auch die neuen Testmethoden.
- Odoo ist lokal nicht installiert; die neuen Odoo-Tests sowie vollständige CI und Upgradeprüfung sind noch nicht nachgewiesen. Das Modulmanifest ändert ausschließlich die Versionsnummer.
- Der Resolver bleibt ausdrücklich schreibgeschützt und ungesperrt. Konsistenzprüfung ersetzt keine transaktionsübergreifende Sperre und keine Aktualisierung der ORM-Caches. Noch offen sind insbesondere implizite Mengen-/Einheitenänderungen, parallele Änderungen, persistente Entscheidungen mit unveränderlichen Akteuren und Zeitstempeln sowie verbindliche Bestell-/Versandpfade. Keine Freigabewirkung aktiviert.

Nächster Schritt: gemeinsames Sperr- und Refresh-Protokoll für Bestellungen, Positionen, Produkte und vollständige UoM-Hierarchien, inklusive Prüfung der Sperrreihenfolge gegenüber bestehenden Schreibpfaden. Danach persistentes Antragsmodell und serverseitige Freigabesperren. Keine Änderung an main, Produktivdaten, historischen Bestellungen, Lagerbuchungen oder Angebots-EK.
