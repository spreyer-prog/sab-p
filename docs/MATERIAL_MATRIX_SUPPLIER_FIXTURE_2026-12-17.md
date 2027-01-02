# 17.12.2026 – Lieferantenstatus: isolierte Regressionen und bestätigte GUI-Zuordnung

Ausgangs-HEAD `67856729bbce4c7999e7bdbdc509c8326ed49ec5`, Modulversion 19.0.5.178.164 unverändert.

## Tatsächlich gelesene CI
- [Schnelltests 50082937481](https://github.com/spreyer-prog/sab-p/actions/runs/50082937481): failure, 1516 Python-Tests, 11 Errors in test_matrix_native_link_integrity; JavaScript success. Job 154408284414: AttributeError auf `Record._sab_purchase_workflow_order`, die nach dem neuen Lieferantenstatus notwendige Testfixture fehlt.
- [Community 50082937494](https://github.com/spreyer-prog/sab-p/actions/runs/50082937494): success. Job 154408283904: 399 reguläre Odoo-Tests ohne Failures/Errors, 5 PostgreSQL-Tests, 2 Mindestbestandsprüfungen erfolgreich. Tatsächlicher Browserabschluss LIVE_MATRIX_GUI_SUPPLIER_APPLY_PASS: Lieferantenartikel dauerhaft zugeordnet, UV3 10 Stück, Angebots-/Technik-/Einkaufs-EK 60/90/80 EUR, andere Verteiler unverändert.
- Separate native Sollproben weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine Aggregationsabnahme.

## Korrektur
Das bisherige synthetische Testfixture erhält den von der realen Matrix verwendeten Firmen-/Workflowkontext, Lieferantenartikel und Auswahlservice. Keine bestehende Assertion entfernt, kein Produktionscode geändert. Drei zusätzliche isolierte Fälle prüfen gültige/ungültige Lieferantenauswahl mit Cache, AccessError und fremde Firma ohne Verschleierung der nachgewiesenen Bestell-/Fehlmengen.

Lokale Ausführung: die unveränderte vollständige Collector-Datei und ursprüngliche Testdatei wurden aus dem gelesenen Quellcode lokal rekonstruiert und anhand der Git-Blob-SHA (5dcfe26fd96364e133fd416cab68eaa79730e97a / cd5caec4087ee24883614990d0ee243bc64a7796) identisch verifiziert; die beiden importierten Rechenfunktionen wurden aus dem Original übernommen. Ausgang reproduziert 11/11 Errors, Kandidat 14/14 Tests erfolgreich; py_compile beider Dateien erfolgreich. Kandidaten-Testblob 21b572c79950360c8ad3746fec8d0aff4ba31452. Keine lokale Odoo-Laufzeit. Neuer vollständiger CI-Nachweis offen.

## Grenzen / nächster Schritt
GitHub-API verfügbar; direkter Checkout und HTTP-DNS fehlgeschlagen. Chromium 144.0.7559.96 tatsächlich gestartet; Odoo.sh-Navigation net::ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder Enterprise-Logs. Ausgangs-Commit ohne Odoo.sh-Status. Kein Zugriff auf produktive oder historische Datensätze, keine Änderungen an main, kein Merge. Die persistente Mehrfachallokation ist weiterhin das wesentliche offene Funktionspaket; die bestehende 1:1-Architektur nicht ohne tatsächliche native Lifecycle-Tests und koordinierte Umstellung von Bestell-, Lager-, Retouren- und Rechnungszuordnungen ändern. Revisionsübergreifende Abrechnung und Enterprise-Gesamtabnahme bleiben offen.
