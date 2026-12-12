# Native Report-Versandgrenze – 19.0.5.147.0

Ausgangspunkt: `7cfcb130f3d641bc2e95956a5f31a2c83e0fac0e`, 08.12.2026. Beide GitHub-Workflows erfolgreich; kein Odoo.sh-Commitstatus. Nur Entwicklungsbranch.

- Die beiden nativen Odoo-Einkaufsberichte (Anfrage und Bestellung) prüfen vor PDF-, HTML- und Text-Rendering die bestehenden aktuellen Gruppenfreigaben für offene SAB-P-Bestellungen. Der PDF-Check erfolgt vor eventueller Wiederverwendung einer Report-Anlage. Keine neue Technikfreigabe.
- Bericht und tatsächliche IDs werden aus der nativen Renderer-Schnittstelle bestimmt; keine Freigabedaten aus dem Kontext. Die Bestellungen bleiben in der aufrufenden Umgebung, nicht in der sudo-Umgebung der Report-Aktion.
- Odoo 19 markiert die HTTP-Reportwege readonly. Der Standard-Download fängt Ausnahmen ab, sodass der automatische Wechsel auf die Primärdatenbank bei SELECT FOR UPDATE nicht garantiert ist. Deshalb wählen die beiden bekannten nativen Reportnamen und ihre Aktions-XML-IDs für die Standard-Report- und Download-Route gezielt einen Read/Write-Cursor. Andere und fehlerhafte Reportanfragen behalten den Standard.
- Keine Änderung von Angeboten, Buchungen oder Bestellhistorie. Die bestehende Freigabelogik begrenzt die neue Prüfung auf offene SAB-P-Bestellungen. Andere Reportnamen bleiben unberührt, ebenso bereits bestätigte/stornierte Bestellungen hinsichtlich der Ampelprüfung.

## Prüfungen und Grenzen

Odoo-19.0-Community-Quellen für ir.actions.report, ReportController und HTTP-Cursor-Auswahl eingesehen. Sechs isolierte Tests mit Doubles bestanden; drei neue Python-Dateien syntaktisch kompiliert. Keine lokale Odoo-/PostgreSQL-Laufzeit. Insbesondere tatsächliche Controller-Vererbung in Enterprise, Rollen-/Portalverhalten, Replica-Routing, QWeb-Rendering und gleichzeitige Änderungen müssen mit echter Odoo-Testdatenbank bestätigt werden. Keine Aussage über SMTP, direkte Attachment-Downloads, alternative Reportnamen oder bereits erzeugte E-Mail-Anlagen. Die isolierten Tests sind keine HTTP-Integrationstests.

Nächster Schritt: tatsächliche Mailwarteschlange und Bindung des versandten Dokuments an den geprüften Revisionsstand; echte HTTP-Regressionen für die Reportwege, bevor eine vollständige Versandsperre behauptet wird.
