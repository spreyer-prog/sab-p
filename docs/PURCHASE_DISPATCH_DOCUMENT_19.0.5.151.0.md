# Kaufmännischer Versand-Belegfingerabdruck 19.0.5.151.0 – 09.12.2026

Ausgangs-HEAD `1a27c3dfa17e0b7c6423a79047aa33fca7bd2ff1`. Beide GitHub-Workflows erfolgreich; kein Odoo.sh-Commitstatus.

## Implementierung

Reiner Python-Helfer `dispatch_document_digest(header, lines)` mit explizitem versioniertem Feldvertrag und SHA-256. Kopf enthält Firmen-/Bestell-/Lieferantenidentität, Währung, Zahlungsbedingung, Lieferziel/-weg, Incoterm/-Ort, Fiskalposition, Referenzen, Termine und Hinweise. Positionen enthalten Identität, Reihenfolge, Typ, Artikel, Einheit, Text, Menge, Preis, Rabatt, Termin und Steuer-IDs; Notiz- und Abschnittszeilen gehören ausdrücklich dazu. Exakte rationale Zahlennormalisierung ohne Rundung, kanonische Steuerreihenfolge und Positionssortierung; fehlende/fremde Felder und doppelte Positions-IDs werden abgelehnt.

Der Helfer ist noch nicht an das ORM oder den gesperrten Signal-Snapshot angebunden. Feldnamen im Vertrag sind semantische Namen, keine Zusicherung identischer Odoo-Feldnamen. Keine neue Sperre, kein Migrationsskript, keine zweite Technikfreigabe. Bestehende Angebots-, Buchungs- und Bestellhistorie bleibt unberührt.

## Nachweis und Grenzen

6 isolierte Python-Tests auf synthetischen Daten bestanden, einschließlich Änderungen an jedem definierten Feld, Reihenfolge/Normalisierung, Notizzeilen, ungültige Daten und Preispräzision. Syntax beider neuen Python-Dateien bestanden; Git-Blob-SHAs entsprechen den lokal getesteten Dateien. Keine lokalen Odoo-/PostgreSQL-Tests. Neue GitHub Actions und Odoo.sh noch nicht bestätigt.

Ein Wertehash ist keine monotone Revision: Änderung mit Rückänderung ergibt denselben Hash. Die Steuer-/Partner-/Adress-IDs erfassen keine Änderungen an den referenzierten Stammdaten. Gerenderte PDF-Bytes, Empfänger, Mailtext, aktuelle Gruppenentscheidungen und Queue-Zuordnung bleiben separat zu sichern. Kein vollständiger Beleg- oder Versandnachweis. Nicht veröffentlichte parallele Arbeitsstände sind nicht einsehbar.

## Nächster Schritt

Serverseitigen Adapter gegen tatsächliche Odoo-19-Felder prüfen; Kopf und alle Zeilen einschließlich Anzeigezeilen unter den vorhandenen Sperren erfassen. Stammdaten-/Reportabhängigkeiten, echte Anlagenbytes und Empfänger gesondert absichern. Erst danach geschützte Queue-Bindung und SMTP-Prüfung mit Retry-, Altmail-, Rollen- und Paralleltransaktionstests.
