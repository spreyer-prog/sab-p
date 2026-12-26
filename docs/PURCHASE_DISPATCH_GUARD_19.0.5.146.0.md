# Native Versandvorprüfung – 19.0.5.146.0

Ausgangspunkt: `8d1fc6924c1628a21c5ea6d8ccc30c3edb1cbe3d` (19.0.5.145.0), 08.12.2026. Nur Entwicklungsbranch. Beide GitHub-Workflows des Ausgangscommits sind erfolgreich; kein Odoo.sh-Commitstatus vorhanden.

## Umsetzung

- Bestehende Einkaufsrollenprüfung bleibt erhalten. Bei offenen SAB-P-Bestellungen (draft, sent, to approve) wird zusätzlich die vollständige aktuelle Artikel-Gruppenfreigabe vor Öffnen des nativen RFQ-Maildialogs und vor der nativen RFQ-Druckaktion geprüft.
- Der Odoo-19-Composer ruft nach Auswertung der tatsächlichen Empfänger-Datensatz-IDs die Methoden `_action_send_mail_comment(res_ids)` bzw. `_action_send_mail_mass_mail(res_ids, auto_commit=False)` auf. Die erste Methode prüft alle offenen SAB-P-Bestellungen vor der nativen Nachrichtenerzeugung erneut. Kein Vertrauen in einen aus dem Kontext übergebenen Freigabestatus, Template-ID oder die Prüfung beim Öffnen.
- Massenmail für offene SAB-P-Bestellungen wird vorsorglich abgelehnt: der Standard kann zwischen Versandbatches committen und so Transaktionssperren verlieren. Normaler Bestell-E-Mail-Dialog bleibt der vorgesehene Weg. Der Composer-Kommentarmodus wird bei offenen SAB-P-Bestellungen unabhängig von der Vorlage geprüft; dies kann auch interne Composer-Nachrichten betreffen. Normale Chatter-Notizen werden hier nicht verändert.
- Nicht-SAB-P, bereits bestätigte/stornierte Bestellungen und andere Composer-Modelle unterliegen keiner nachträglichen Ampelprüfung. Angebotsbasis, Lagerbuchungen und historische Bestellungen werden nicht geändert. Keine zweite Technikfreigabe.

## Nachweis und Grenzen

- Odoo 19.0 Community-Quellen für purchase.order und mail.compose.message wurden auf die Methodensignaturen geprüft.
- Sechs isolierte Tests mit Recordset-Doubles bestanden (echte neue Methoden, simulierte ORM- und Genehmigungslogik). Python-Syntax der neuen Modelldatei, isolierten Tests und beiden neuen Odoo-Testmethoden lokal geprüft. Neue Odoo-Transaktionstests wurden ergänzt, aber lokal nicht ausgeführt.
- Noch offen: native Mailvorlagen, Rendern/Download direkt über ir.actions.report, direkte message_post/mail.template/mail.mail-Aufrufe, Versand aus bereits gefüllter Mailwarteschlange, zeitversetzte Composer-Nachrichten, beim Öffnen bereits gerenderte veraltete Anlagen, tatsächliche Zustellung und parallele Transaktionen. Die native RFQ-Druckaktion ist nicht gleich der PDF-Rendergrenze; die native Composer-Erzeugung ist nicht gleich der SMTP-Sendgrenze.
- Keine vollständige Versandsperre oder Odoo.sh-Integration behaupten. Kein Zugriff auf produktive Daten. Die Odoo-19-Enterprise-Laufzeit und eine lokale PostgreSQL-/Odoo-Instanz sind nicht verfügbar.

## Nächster Schritt

Bestellbezogene ausgehende Mail-Warteschlange und Report-Ausgabewege anhand der Odoo-19-API und des SAB-P-Berichtscodes gesondert absichern. Nicht pauschal sämtliche Chatter-, Erinnerungs- oder historischen Dokumentpfade blockieren. Frische Freigabe und tatsächlicher Dokument-/Versandinhalt müssen zusammenpassen. Integration und Rollen in einer Testdatenbank verifizieren.
