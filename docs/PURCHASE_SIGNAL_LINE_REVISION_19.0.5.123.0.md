# Artikel-Ampel – Positionsrevision 19.0.5.123.0

## Umfang

Auf der nachweislich in GitHub CI grünen Basis 6e070d66be9fe5f4868c767465fd1a44182d4a04 wird eine neue systemseitige Metadaten-Spalte am nativen Odoo-Bestellpositionsmodell ergänzt. Explizite ORM-Änderungen an Artikel, Menge, Bestelleinheit, Zielbestellung oder Positionstyp erhöhen die Positionsrevision einmal je Schreibvorgang. Eine Rückänderung erhöht sie erneut. Unveränderte Werte und andere Felder bleiben ohne Erhöhung. Neue Datensätze beginnen bei 1; Client und Context dürfen die Revision nicht vergeben oder ändern. Zeilensperre in ID-Reihenfolge und Cache-Aktualisierung schützen vor einem aus alten Werten berechneten Zähler. Die bestehende Freigaberollenprüfung und alle bestehenden Bestellmethoden bleiben erhalten.

Dies ist noch keine Freigabeentscheidung und keine Gelb-/Rot-Bestellsperre. Es werden keine Bestellmengen, Preise, Angebote, Lagerbewegungen oder bereits gebuchten Geschäftsvorfälle geändert. Keine Datenmigration mit fachlichen Änderungen. Es gibt keine zweite technische Freigabe.

## Prüfungen

- Vorheriger Commit: GitHub Schnelltests [47929346252](https://github.com/spreyer-prog/sab-p/actions/runs/47929346252) und Community-Integration [47929346338](https://github.com/spreyer-prog/sab-p/actions/runs/47929346338) erfolgreich. Der Community-Job und sein Testnachweisschritt sind erfolgreich abgeschlossen. Kein Odoo.sh-Status über GitHub verfügbar.
- Drei neue Python-Dateien lokal per compileall geprüft; vier isolierte Tests bestanden. Git-Blob-SHAs stimmen mit den lokal geprüften Dateien überein.
- Drei neue Odoo-Transaktionstests (Mengenänderung/Rückänderung, Manipulationsschutz, Mehrfachänderung) sind in der verbindlichen Community-Testauswahl enthalten. Ergebnis für den neuen Commit noch offen.

## Abgrenzung und nächste Schritte

- Die neue Revision verfolgt explizite ORM-Schreibvorgänge; rein berechnete Änderungen ohne explizites write sowie Änderungen der Firma auf der übergeordneten Bestellung und an UoM-Definitionen sind noch separat abzusichern. Aktuelle Werte und Revisionen müssen gemeinsam unter geeigneten Sperren geprüft werden. Keine Freigabe anhand der Revision allein.
- Bestellpositionswechsel, Textpositionen, Kopien/Importe, alte Datenbank-Upgrades und parallele Transaktionen müssen zusätzlich in einer echten Odoo-Datenbank geprüft werden. Insbesondere ein konsistenter Sperrablauf für Bestellung, Artikel und Position ist vor dem verbindlichen Freigabeworkflow erforderlich.
- Persistentes Antrags-/Entscheidungsmodell, Rollen, Pflichtbegründung, Benachrichtigung, geschützte Freigabe-/Versandpfade und UI sind noch offen. Keine Aktivierung einer vermeintlich vollständigen Artikel-Ampel vor Abschluss dieser Punkte.
