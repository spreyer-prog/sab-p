# Artikel-Ampel – monotone Regelrevision 19.0.5.122.0

## Umfang

Die vorhandenen reinen Ampel-Policy- und Storage-Helper verlangen eine monotone Regelrevision. Ohne diese könnte eine früher genehmigte rote/gelbe Regel nach Änderung und Rückänderung erneut zu einem alten Schlüssel passen. Der neue produktbezogene ORM-Baustein startet bei Revision 1, erhöht sie bei expliziten Änderungen an Ampelfarbe, Höchstmenge, Referenzeinheit oder Unternehmen und bewahrt sie bei unveränderten Werten und anderen Stammdatenänderungen. Ein neu angelegtes bzw. kopiertes Produkt beginnt mit einem eigenen Geltungsbereich. Direkte Revisionsvorgaben beim Erstellen werden durch 1 ersetzt, direkte Revisionsänderungen abgewiesen. Schreibrechte bleiben unverändert. Zeilensperre in ID-Reihenfolge und Cache-Aktualisierung schützen vor einem aus veralteten Werten berechneten Zähler; echte parallele Transaktionen müssen noch geprüft werden.

Die Revision ist ausschließlich eine neue Metadaten-Spalte am Produktstamm. Keine Bestellungen, Mengen, Lagerbewegungen, Angebote, Technik-Snapshots oder Freigabehistorien werden geändert. Es wird keine Ampelentscheidung erzeugt. Die Reihenfolge Technik -> Einkauf bleibt unverändert.

## Prüfungen

- Drei neue isolierte Revisions-Tests lokal bestanden; neue Modell-, Test- und Tooldateien mit Python compileall geprüft und Git-Blob-SHAs abgeglichen.
- Vier neue Odoo-Transaktionstests: Regeländerung/Rückänderung, unveränderte Updates, Schutz gegen direkte/contextbasierte Manipulation und Kopie, Varianten- und Mehrfachänderung. Diese sind in der Community-Testauswahl aufgenommen, aber noch nicht lokal in echter Datenbank ausgeführt.
- Der vorherige Community-Lauf für b6d7990 war grün, enthielt jedoch nicht TestSabStandardPurchaseBridge. Die gesamte Klasse ist jetzt Pflichtbestandteil der Logprüfung; ein fehlender Teststart kann nicht mehr als erfolgreiche gezielte Abnahme gelten.
- Kein lokales Odoo-19-/PostgreSQL-Testsystem vorhanden. Kein aktueller Odoo.sh-Nachweis. Vor dem Einsatz sind Registry- und Upgradeprüfung, Import- und echte Nebenläufigkeitstests offen.

## Folgeschritte

1. Revisionsschutz auf Bestellpositions-Geltungsbereich ergänzen, insbesondere Artikel/Menge/Einheit/Zielbestellung und Regelkonversion; Änderungen an der Definition einer Mengeneinheit (nicht nur am Produktverweis) gesondert absichern.
2. Persistentes, rollen- und unternehmensgebundenes Antrags-/Entscheidungsmodell mit Pflichtbegründung, serverseitigem Schlüssel und unveränderlicher Entscheidung einführen.
3. Alle verbindlichen Bestell- und Versand-/Druck-/ORM-Pfade gemeinsam absichern, konfigurierte Empfänger und Bedienoberfläche anbinden. Historische Bestellungen nicht nachträglich sperren oder umschreiben. Gelb-Grenze je Bestellposition, Rot unabhängig von positiver Menge, keine zweite pauschale Technikfreigabe.

Die vollständige Artikelampel ist ausdrücklich noch nicht fertig oder abgenommen.
