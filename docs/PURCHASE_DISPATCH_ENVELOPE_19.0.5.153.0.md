# Versand-Payload und SMTP-Umschlag 19.0.5.153.0 – 09.12.2026

Ausgangs-HEAD `a3575991475405ec4daa3589c1d84590dc6ef11d`. Beide GitHub-Workflows erfolgreich; kein Odoo.sh-Commitstatus.

## Implementierung

Zwei getrennte, versionierte reine Python-Verträge ergänzen den bestehenden Signal-/Belegsnapshot. Beide binden Bestell-ID, Signal-Digest und Beleg-Digest:

- `dispatch_payload_digest`: tatsächlicher serverseitig aufgelöster Umschlag-Absender und Empfänger (einschließlich BCC, soweit der Aufrufer sie auflöst), Reply-To, Betreff, HTML- und Textinhalt sowie geordnete Anlagen mit Dateiname, Medientyp, Länge und SHA-256 der dekodierten Bytes. Keine Sortierung, Normalisierung oder Deduplizierung der Empfänger oder Anlagen. Keine Anlage ausschließlich anhand ihrer Datenbank-ID akzeptieren.
- `dispatch_transport_digest`: tatsächliche SMTP-Umschlagadressen und exakte final serialisierte MIME-Bytes; anderer Versionsbereich. Bindet auch BCC außerhalb der MIME-Header. Der Transport-Digest kann sich bei Message-ID, Datum, MIME-Grenzen, Headern oder Serialisierung ändern. Er darf nicht mit dem Payload-Digest gleichgesetzt werden.

Beide Verträge sind Fingerabdrücke, keine Berechtigung und keine Signatur. Keine Prüfung, dass die übergebenen Werte tatsächlich aus einer bestimmten Bestellung, PDF-Revision oder einem zulässigen SMTP-Aufruf stammen. Der Aufrufer muss dies künftig serverseitig erzwingen. Routingwerte werden nur strukturell auf leere/Steuerzeichenwerte geprüft; kein Mailbox-Parser. Leerer SMTP-Reverse-Path ist für Bestellmail nicht vorgesehen. Die Payload erfasst keine vollständigen MIME-Header, Content-ID/Disposition oder sonstigen Transportmetadaten; diese sind im finalen MIME-Digest enthalten.

## Tests und Grenzen

7 isolierte Python-Tests und Syntax beider neuer Python-Dateien lokal erfolgreich. Testet Änderungen der Bestell-/Snapshotbindung, Inhalt, Empfängerreihenfolge und -mehrfachheit, BCC, Anlagenbytes/-metadaten, Unicode und ungültige Datentypen. Kein Odoo-Import oder operative Anbindung; keine Schema-/Migrationsänderung, keine zweite Technikfreigabe. Lokal keine Odoo-/PostgreSQL-/Docker-Laufzeit. Nicht veröffentlichte parallele Arbeitsstände nicht einsehbar. GitHub-CI für das neue Paket und Odoo.sh gesondert nachweisen.

## Nächster Schritt / Abnahme

Odoo-19-Mailpfade anhand des gepinnten Quellstands prüfen: konkrete Mailvarianten je Empfänger, Absenderumschreibung, inline/URL-Anlagen und SMTP-Serialisierung; danach private serverseitige Aufnahme und geschützte persistente Queue-Bindung. Vor realer Aktivierung aktuelle Gruppenentscheidung und Belegrevision erneut prüfen, Altmail/Retry/Teilversand/fehlgeschlagenen SMTP-Aufruf, Transaktionsgrenzen, reguläre Odoo-Mails und historische Bestellungen testen. Keine globale SMTP-Sperre ohne Nachweis der korrekten Zuordnung und keine Sperrung anderer E-Mails. Keine produktiven Testmails.
