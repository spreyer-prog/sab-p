# Artikel-Ampel – gesperrte Ermittlung des Geltungsbereichs (19.0.5.128.0)

## Entwicklung am 08.12.2026

Ausgangscommit `9c74e43ab9cf30d7cae2844bc9c203d41fb3e617`. [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47976077057) und [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47976076851) erfolgreich. Kein Odoo.sh-Commitstatus. Branchstand, veröffentlichte Branches, offener Pull Request und Koordinationsdokument geprüft; keine parallele Veröffentlichung desselben Pakets erkennbar. Unveröffentlichte Arbeitskopien sind nicht einsehbar.

## Implementierung

Private Methode `purchase.order.line._sab_locked_signal_scopes()` für eine ausgewählte Positionsmenge. Nach ORM-Flush werden die Bestellköpfe, Positionen, Produktvarianten, Vorlagen und alle beteiligten Mengeneinheiten einschließlich Vorfahren in deterministischer Reihenfolge je Tabelle gesperrt. Der Resolver aktualisiert die ORM-Caches zwischen den Stufen, prüft die Bestellzuordnung und Mengeneinheitenhierarchie erneut und verwendet erst dann den v2-Geltungsbereich. SQL-Tabellen sind fest zugelassen, IDs werden parametrisiert, dedupliziert, sortiert und auf Existenz geprüft.

`FOR UPDATE NOWAIT` vermeidet Warten auf konkurrierende Schreibtransaktionen; Konflikte werden im Savepoint abgebrochen, Serialisierungsfehler bleiben dem Odoo-Transaktionsretry überlassen. Die bestehenden Schreibpfade werden nicht umgebaut. Nach erfolgreicher Ermittlung müssen spätere Genehmigungs- und Prüfoperationen in derselben Transaktion stattfinden.

## Prüfungen und Grenzen

- Neue Modell- und isolierte Testdatei lokal kompiliert; vier isolierte SQL-Vertragstests mit Cursor-Double bestanden. Beide Git-Blob-SHAs stimmen mit den geprüften lokalen Dateien überein.
- Zwei Odoo-Testmethoden für Batch/Notiz/Regel- und UoM-Änderung sowie leere Auswahl/ungültige Menge vorbereitet; der Ausschnitt wurde separat lokal kompiliert und sein Blob abgeglichen. Die vollständige kombinierte Testdatei und das Gesamtmodul werden durch CI geprüft. Die vorhandene Community-Testauswahl und ihr Logprüfer erfassen die neuen Methoden automatisch.
- Keine lokale Odoo-Laufzeit. Die neuen Datenbanktests, echte konkurrierende PostgreSQL-Transaktionen und Odoo.sh-Upgrade sind noch nicht nachgewiesen. Die isolierten Tests prüfen nur SQL-Vertrag und Eingabevalidierung, nicht PostgreSQL-Sperrverhalten.
- Die Methode sperrt nur die ausdrücklich ausgewählten Positionen. Vollständige Bestellmitgliedschaft einschließlich neu hinzugefügter Positionen, implizite ORM-Mengenänderungen, gemeinsame Transaktionsgrenzen mit den Bestell-/Versandpfaden sowie die Sperre persistenter Anträge und Entscheidungen müssen vor einer verbindlichen Aktivierung gesondert abgesichert werden.
- Keine Freigabewirkung aktiviert; kein Zugriff auf Produktivdaten, keine historischen Bestell-/Lageränderungen und kein Merge.

Nächster Schritt: geschütztes persistentes Antragsmodell mit serverseitig bestimmtem Schlüssel, Akteur, Begründung und Zeitstempel; danach vollständige Bestellmitgliedschaft und Entscheidungssperren sowie konkurrierende Transaktionstests vor Aktivierung der Bestellsperre.
