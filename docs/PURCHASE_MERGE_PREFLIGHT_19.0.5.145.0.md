# Merge-Vorprüfung – 19.0.5.145.0

Ausgangscommit: `3206e896f5be5f9479b154722c0765be43a13175`. Beide GitHub-Push-Workflows melden success (48148599379 Community, 48148599392 Schnelltests). Kein aktueller Odoo.sh-Nachweis.

## Änderung

- Der bisherige Pfad sent → cancel → draft widerspricht der geschützten Statusmaschine. Die Stornierung kann außerdem Bedarfslinks lösen, bevor Positionen verschoben werden.
- Statt einer neuen Umgehung wird die Zusammenführung mehrerer Belege innerhalb derselben Gruppe abgewiesen, sobald eine RFQ bereits versendet ist. Einzelne versendete Anfragen bleiben unverändert und können weiterverarbeitet werden. Kein automatischer Neuversand und kein Eingriff in versendete oder abgeschlossene Belege.
- Vor der Gruppierung: Schreibrechte, Einkaufsrolle, bestehende geordnete Kopfsperren, Cache-Aktualisierung. Alle Gruppen werden vor dem ersten Verschieben/Stornieren geprüft.
- Entwürfe werden nur bei identischem Lieferant, Firma, Währung, Vorgangstyp und Lieferadresse zusammengefasst. Andere Gruppen bleiben getrennt. Bestehende native Bestell- und Ampelfreigaben werden nicht verändert.
- Keine Migration, keine zweite Technikfreigabe. Kein Eingriff in Produktivdaten.

## Tests und Grenzen

Fünf isolierte Tests der tatsächlichen Hilfsfunktionen und AST-Vorprüfungsvertrags, Python-Syntax der zwei geänderten/neuen Python-Dateien und der zwei ergänzten Odoo-Testmethoden lokal geprüft. Odoo-Tests ergänzt, lokal nicht ausgeführt. Odoo, PostgreSQL und Docker sind in der lokalen Laufzeit nicht verfügbar.

Die Beschränkung versendeter Anfragen ist bewusst konservativ; ein fachlich vollständiger Änderungs-/Neuanfrageworkflow benötigt separate Abnahme. Vergleich weiterer Konditionen (z. B. Zahlungsbedingungen), echte ORM- und Mehrfirmenregression, Bedarfslinks, konkurrierende Transaktionen und Odoo.sh-Upgrade bleiben offen. Die Versand-/Druck-/Mailqueue-Prüfung ist nicht Gegenstand dieses Pakets; die vorhandene Lücke ist nicht geschlossen.
