# SAB-P 19.0.5.178.83 – Auftragsbezogene Auswahl der Projektmaterialbedarfe

### 14.12.2026 – 19.0.5.178.83: Projektmaterial über mehrere Kundenaufträge

Ausgang 178.82 (e51bcb16a718e2dc93ac0e3e565a1c4fd6e8a50c): Schnelltests 49181166790 und Community 49181166827 success; gelesene Logs: 1038/1041 isolierte Python-Prüfungen (3 übersprungen), 350 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsdiagnose weiterhin 7 statt 3. Die bestehende projektweite Bevorzugung moderner Beschaffungspakete blendete Gesamtstücklistenbedarf anderer Kundenaufträge desselben Projekts aus. Auswahl nun je Kundenauftrag; aktuelle Projektkennzahlen und Material-Drilldown benutzen denselben Selektor. Keine Doppelzählung der Gesamtstückliste desselben Auftrags, keine stornierten/optionalen Positionen. Fünf isolierte Methodenkörperprüfungen erfolgreich (zwei scheitern auf dem Ausgangscode); native synthetische Regression ergänzt und deren Syntax lokal geprüft. Kandidaten-CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung; keine native Bestellaggregation. [Nachweis](docs/PROJECT_PROCUREMENT_ORDER_SCOPE_19.0.5.178.83.md).

## Fachliche Grenze

Ein freigegebener aktiver Paketbedarf ersetzt die Gesamtstücklistenrepräsentation ausschließlich seines eigenen Kundenauftrags. Mehrere Pakete dieses Auftrags bleiben erhalten. Nicht freigegebene, optionale oder stornierte Paketbedarfe verdrängen keine aktiven Legacy-Bedarfe. Andere Kundenaufträge im selben Projekt bleiben sichtbar. Die Projektkennzahlen und die aufrufbare Materialbedarfsliste verwenden dieselbe Auswahl; leere Auswahl zeigt keine fachfremden Zeilen. Die bestehende Regel zur Vermeidung von Doppelzählungen innerhalb desselben Auftrags bleibt bestehen. Keine Änderung der Disposition, der Bestellerzeugung, von Lagerbewegungen oder historischen Belegen.

## Prüfumgebung

Authentifizierter GitHub-API-Zugriff; direkter Git-Checkout nicht möglich (DNS-Auflösung github.com fehlgeschlagen). Chromium und Playwright lokal gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, kein authentifizierter Build-/Logzugriff. Kein lokales Odoo/PostgreSQL. Die fünf lokalen Tests führten den rekonstruierten tatsächlichen Methodenkörper mit isolierten Recordset-Stubs aus; kein Odoo-Laufzeitnachweis. Native Regression verwendet ein modernes Paket mit 6 Stück à 25 EUR und einen zweiten Kundenauftrag mit 2 Stück à 25 EUR, erwartet 8 Stück/200 EUR und beide IDs im Material-Drilldown. Kandidaten-CI separat prüfen.
