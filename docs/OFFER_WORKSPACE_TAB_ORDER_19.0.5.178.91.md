# 19.0.5.178.91 – Angebotsregisterfolge und native CI-Abdeckung (14.12.2026)

Ausgang: `0cfd192af0038e8893eb258d401ec2bf23334dd8`, ausschließlich `agent/leitfaden-gesamtstand`.

## Reproduzierter Fehler

Vom Auftraggeber bereitgestelltes Odoo.sh-install.log des Entwicklungsbuilds 43972927: 14.12.2026 08:04:41 UTC, `TestSabOfferCalculationWorkspaces.test_compiled_view_has_conditional_columns_and_separate_material_tab`: `sab_purchase_ntg_reviews != sab_calculation`. Ergebnis 1 failed, 0 errors of 635 tests. Der SHA dieses Builds ist im Ausschnitt nicht belegt; dieselbe fehlerhafte Quellreihenfolge ist auf dem Ausgangs-HEAD nachgewiesen. Kein authentifizierter Browser in diesem Lauf; Build nicht direkt geprüft.

## Korrektur

In derselben XML-Vererbungsanweisung vor order_lines die unveränderte Kalkulationsseite vor die unveränderte NTG-Seite verschoben. Die vorhandene nachgelagerte Switchboard-Vererbung fügt Materialkalkulation unmittelbar nach Kalkulation ein. Sollfolge: Kalkulation, Materialkalkulation, Technische Nachträge, native Auftragspositionen. Die ursprüngliche Warnung vor offenen Nachträgen, Sichtbarkeitsregeln, Aktionen, Rollen, Angebotsinhalte und Rechnungslogik bleiben erhalten. Keine Änderung an historischen Daten.

Vor Veröffentlichung tatsächliche XML-Quelltexte auf eindeutige Blockgrenzen, unveränderte Inhalte, ausgeglichene XML-Tagstruktur und Einfügefolge geprüft. Dieselbe strukturelle Simulation reproduziert die falsche Ausgangsreihenfolge und liefert die erwartete Kandidatenfolge. Das ist keine echte Odoo-View-Kompilierung. Zusätzlicher isolierter lxml-Quellvertrag und erweiterter bestehender nativer get_view-Test sichern Nachtragsseite, Sichtbarkeit und Aktionen. Die gesamte Testklasse wird in die verpflichtenden Community-Integrationstests aufgenommen, da sie bislang nicht in TARGETS enthalten war. Kandidaten-CI und Odoo.sh/GUI noch nicht nachgewiesen.

## Ausgangs-CI und offene Grenzen

Schnelltests 49240230352 und Community 49240230405 erfolgreich. Gelesene Logs: 1097 isolierte Python-Prüfungen (6 übersprungen), 354 native Tests ohne Fehler, 5 PostgreSQL-Tests, 2 Mindestbestandsproben PASS. Die separate native Aggregationsdiagnose meldet weiterhin 7 statt 3. Keine vollständige revisionsübergreifende Fakturierung, keine produktive Freigabe. Kein lokaler Odoo-Prozess und keine direkte Git-Netzverbindung im Arbeitscontainer; der GitHub-Connector ermöglicht eine isolierte Kandidatenbaum-Erstellung und sichere Veröffentlichung mit erwarteter HEAD-Prüfung. Keine Rechteerweiterungen zur Warnungsunterdrückung.

Nächster Schritt: tatsächliche Kandidaten-CI prüfen, danach weiterhin offene native Bestellaggregation und Abrechnungsintegration bearbeiten.
