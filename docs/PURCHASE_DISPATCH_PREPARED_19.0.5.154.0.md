# Native Mailvarianten 19.0.5.154.0 – 09.12.2026

Ausgangs-HEAD `aa41ee19dff328641ecedfaba45ac2151f8eb4ec`. Beide GitHub-Workflows erfolgreich; kein Odoo.sh-Commitstatus.

## Implementierung

Der neue, getrennt versionierte `dispatch_prepared_digest` erfasst die vollständige geordnete Liste aus Odoo `mail.mail._prepare_outgoing_list` vor der Mutation im nativen `_send`-Loop. Bindet Mail-ID, mail.message-ID, Bestell-ID, Signal-/Beleg-Digest, den tatsächlich an den MIME-Builder zu übergebenden Absender, generische To/Cc-Gruppen, personalisierte Partnervarianten, formatierte und normalisierte Adressen, rohe Adresswerte, HTML/Text, Referenzen, Message-ID, Antwortadresse, geordnete Header und native Anlagen-Tupel (Name, rohe Bytes, MIME-Typ). Unbekannte Variantenformen, fremde Dokumentzuordnung und unzulässige Datentypen führen zu Fehler statt stiller Auslassung. Kein Umsortieren, keine Deduplizierung, keine Mutation der Varianten. Bestehende Payload- und Transport-Digests bleiben unverändert.

Private ORM-Methode `mail.mail._sab_capture_prepared_purchase_dispatch` prüft Leserechte an Mail und Bestellung, Einkaufsrolle und offene SAB-P-Bestellung und bindet die vorbereitete Liste an den gesperrten Bestellsnapshot. Kein automatischer Aufruf, kein Schreiben, keine zweite Erzeugung der vorbereiteten Liste, keine Genehmigungsentscheidung, keine neue Tabelle oder Mail-Sperre. Aufrufer muss tatsächliche Herkunft, Sperren, Freigaben und erneute Prüfung garantieren; die Methode allein ist keine Sicherheitsgrenze.

## Odoo-19-Quellprüfung und konkrete Grenzen

Öffentlicher 19.0-Branch: [mail_mail.py](https://github.com/odoo/odoo/blob/19.0/addons/mail/models/mail_mail.py), Blob `3b4987552ca6d6493ee3dd668c1d5950df7789af`; [ir_mail_server.py](https://github.com/odoo/odoo/blob/19.0/odoo/addons/base/models/ir_mail_server.py), Blob `f424b8eccd18ff9cd67d22ff3b1f5a390ba22dfd`. Kein Nachweis des exakt gepinnten Community-Images oder Enterprise-Stands.

- `_prepare_outgoing_list` kann Partner variantenweise personalisieren und Anlagen in Links mit Zugriffstoken umwandeln. Ein erneuter Aufruf nur zur Prüfung wäre nicht notwendigerweise nebenwirkungsfrei. URL-/Linktext wird erfasst, die verlinkte Datei selbst nicht; dies ist keine Freigabe veränderlicher Linkanlagen.
- `_send` entfernt `email_to_normalized` und `partner_id` aus den Varianten, baut MIME auf und sendet je Variante. Sonderheader können die tatsächliche Empfänger-/Absenderauflösung beeinflussen. Ungeprüfte Header-Datentypen bleiben im neuen Vertrag gesperrt; vor Aktivierung native Sonderfälle untersuchen.
- `ir.mail_server._prepare_email_message__` kann Absender, Umschlag und Header umschreiben. `smtp.send_message` serialisiert danach; der vorbereitete Digest ist weder finaler MIME- noch SMTP-Nachweis.
- `_split_by_delayed_batch` kann Maildatensätze kopieren und Empfängergruppen aufteilen; eine pauschale Übertragung einer alten Bindung ist unzulässig. Mehrfachsendung und teilweise erfolgreiche SMTP-Aufrufe brauchen gesonderte Zustandsregeln.

## Tests und nächste Abnahme

9 isolierte Python-Tests erfolgreich, davon 6 Datenvertragstests und 3 Tests der tatsächlichen privaten Methodenlogik mit simulierten ORM-Aufrufen. Python-Syntax aller drei neuen/geänderten Python-Dateien geprüft; Blobs mit lokal getesteten Fassungen identisch. Kein echter Odoo-ORM-Test in diesem Lauf, keine produktiven Mails. Lokal fehlen Odoo, PostgreSQL, Docker; nicht veröffentlichte parallele Arbeitsstände nicht einsehbar. GitHub CI und Odoo.sh für den neuen Commit separat nachweisen.

Nächster Schritt: geschützte persistente Queue-Bindung und sichere Klassifikation des zulässigen Bestellversands (nicht alle Bestell-Chatter-Mails). Anhand nativer Mail-Erzeugung und SMTP-Testdouble den tatsächlichen Aufruf, Sperren, Sonderheader, Altmail, Retry und Teilversand nachweisen, erst dann operative Sperre aktivieren. Keine pauschale zweite Technikfreigabe und keine Änderung historischer Bestellungen.
