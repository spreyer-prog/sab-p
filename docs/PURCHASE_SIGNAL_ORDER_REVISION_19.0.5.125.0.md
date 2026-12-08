# Artikel-Ampel – Bestellrevision 19.0.5.125.0

## Umsetzung am 08.12.2026

Ausgangs-HEAD: 8e60359fbb855ec55b4f3a13d3bcf06e2227b0c0. Beide GitHub-Workflows erfolgreich; kein Odoo.sh-Commitstatus.

Native purchase.order erhält eine ausschließlich systemseitig vergebene Bestellrevision. Bei explizitem Wechsel der company_id wird die betroffene Zeile nach Zugriffsprüfung gesperrt, der Cache aktualisiert und die Revision erhöht. Ein Rückwechsel erhöht die Revision erneut. Unveränderte Firmenzuordnung und fachfremde Änderungen erhöhen sie nicht. Mehrfachänderungen erhalten individuelle Revisionswerte. Neue bzw. kopierte Bestellungen starten bei 1; direkte Schreibversuche werden abgewiesen, auch mit manipuliertem Kontext oder sudo.

Keine Bestellaktionen, Mengen, Lagerbewegungen oder bereits vorhandene Freigabeentscheidungen geändert. Die Revision wird noch nicht im aktuellen Freigabeschlüssel verwendet. Der neue Metadatenstand ist kein Bestellschutz. Vor Aktivierung muss ein versionierter Schlüssel die Bestellrevision sowie die noch fehlenden UoM-Revisionen aufnehmen; alte Schlüssel müssen dann fail-closed behandelt werden. Implizite Änderungen, übergeordnete UoM-Faktoren, gemeinsame Sperrordnung (Bestellung, Position, Artikel, UoM, Antrag), parallele Transaktionen und bestehende Datenbankupgrades bleiben zu prüfen.

## Nachweis

- Drei neue Python-Dateien im isolierten Arbeitsverzeichnis erfolgreich mit compileall kompiliert; vier isolierte unittest-Methoden bestanden. Git-Blob-SHAs der drei veröffentlichten Dateien stimmen mit dem lokalen Stand überein.
- Drei neue Odoo-Transaktionstests (Firmenwechsel und Rückwechsel, Schutz und Kopie, Mehrfachänderung) registriert und in die explizite Community-Testauswahl aufgenommen. Noch nicht lokal ausgeführt; Odoo ist im Arbeitscontainer nicht installiert.
- Keine Vollsuite oder Odoo.sh-Abnahme in diesem Lauf. Geänderte bestehende Import-/Konfigurationsdateien werden zusätzlich durch die GitHub-Syntaxprüfung geprüft.
- Keine Änderungen an main, keine Produktivdatenbank verwendet, kein Merge.

Nächster Schritt: UoM-Revisionsschutz mit Berücksichtigung der Referenzhierarchie; danach versionierter Freigabeschlüssel, gemeinsame Sperrung und persistenter Antrag.
