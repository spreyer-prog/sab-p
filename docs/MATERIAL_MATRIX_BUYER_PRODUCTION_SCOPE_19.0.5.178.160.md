# Materialmatrix: Fertigungszähler ohne Fertigungsrechte (19.0.5.178.160)

## Verifizierter Ausgang
- Branch `agent/leitfaden-gesamtstand`, SHA `45b6e85b57b0a61dd93e7235e6cc34c9c5767e77`.
- Schnelltests 50015651876 completed/success.
- Community 50015651641 completed/failure: 396 reguläre native Tests, null Failures/Errors; beide Mindestbestandsproben PASS. Die separate native Aggregationsdiagnose meldet 7 statt 3 bzw. 2 statt 1. Die echte Browserprüfung der Menge, der technischen Freigabe und der Übergabe ausschließlich UV3 ist erfolgreich; neuer Einkaufsabschnitt scheitert vor Öffnen der Lieferantenzuordnung.
- Tatsächlich gelesen: Joblog 154176025610 und Artefakt [17098446637](https://github.com/spreyer-prog/sab-p/actions/runs/50015651641/artifacts/17098446637), insbesondere `matrix-gui-server.log` und `matrix-gui-buyer-failure.png`. Server meldet ACL read denial für sab.production.order, anschließend `Failed to read field sab.project.bom.production_order_ids` im web_read der Paketmaske. Screenshot zeigt den Access Error. Der Fehler ist kein bloß fehlender Selektor.
- Der Zähler production_order_count ist nicht gespeichert und liest production_order_ids; bisher steht er ohne Gruppenbeschränkung in Liste und Formular. Die vorhandenen Produktions-ACLs gewähren Lesezugriff an Projektleiter und SAB-P Mitarbeiter, nicht an reine Einkäufer.

## Operative Korrektur
Fertigungszähler auf diese beiden bestehenden Lesegruppen beschränkt (ORM-Feld und beide Ansichten), Kontextabhängigkeit uid für den nicht gespeicherten Zähler ergänzt; Produktionsaktion in der Maske auf dieselben Gruppen beschränkt. Keine neuen Modellrechte, kein sudo, keine falsche Nullanzeige für unberechtigte Käufer. Normale Fertigung und bestehende rollenbezogene Material-/Bestellaktionen bleiben unverändert. Grundlage: [Odoo 19 Feldzugriff](https://www.odoo.com/documentation/19.0/developer/reference/backend/security.html#field-access).

## Tests und Grenzen
Vier lokale isolierte AST-/XML-Prüfungen an den Kandidatenfragmenten: Gruppen mit bestehenden ACLs abgeglichen, beide Zähleransichten, Produktionsaktion, keine Privilegienerhöhung. Native Rollenregression ergänzt (reiner Käufer ohne Mitarbeiter-/Projektleiter-/Administrator-/Bestellfreigaberolle, keine Feldsichtbarkeit in Liste/Formular, expliziter Feld-/Modellzugriff abgewiesen, tatsächliches web_read der Materialmatrix und verteilerspezifische Einkaufs-/Lieferantenlinks). Der vorhandene echte Community-Browsertest bleibt unverändert in seinen fachlichen Anforderungen und prüft zusätzlich die Abwesenheit des Zählers und der Produktionsaktion. Kandidaten-CI und GUI müssen am neuen Commit belegt werden. Keine lokale Odoo-/PostgreSQL-Laufzeit. Direkter Git-Checkout und Odoo.sh DNS nicht verfügbar, Chromium 144 gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; kein authentifizierter Browser/Build/Enterprise-Log. GitHub-API verfügbar, isolierter per SHA aufgebauter Git-Baum. Kein Eingriff in historische oder produktive Daten, keine zusätzliche Automation, kein Merge.

## Offen
Erneuter echter Einkaufs-GUI-Test (Lieferantenauswahl und UV3 9→10, Angebots-/Technik-/Einkaufs-EK 60/90/100), operative native Bestellaggregation mit persistenten mengenbezogenen Mehrfachallokationen, revisionsübergreifende Abrechnung und Enterprise-Gesamtabnahme. Kein vollständiger Abnahmenachweis.
