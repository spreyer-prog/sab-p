# Projektübergreifende Bestellaggregation: erweiterte native Retouren-/Restmengenabnahme (19.12.2026)

Ausgang `9898a97e4a29ac5ee60204a9ef9286763099ebcb`, Modul 19.0.5.178.194. Reines Test-/Dokumentationspaket; Modulversion unverändert. Kein Eingriff in operative oder historische Bestell- und Lagerdaten, keine Aggregation freigeschaltet.

## Verifizierter Ausgangsstand

- [Schnelltests 50427634142](https://github.com/spreyer-prog/sab-p/actions/runs/50427634142): success. Tatsächliche Joblogs: 1667 Python-Prüfungen OK, 21 JavaScript-Prüfungen bestanden.
- [Community 50427634139](https://github.com/spreyer-prog/sab-p/actions/runs/50427634139): success. 420 reguläre native Tests ohne Failures/Errors; 8 PostgreSQL-Tests, 4 reale ORM-Parallelfälle, 2 Mindestbestandsproben und Community-Matrix-GUI bestanden.
- Gesonderte native Aggregationsdiagnosen: 7 statt 3 und 2 statt 1 weiterhin KNOWN_FAIL. Die grünen Workflows sind keine vollständige Abnahme.
- Chromium 144 tatsächlich gestartet, Navigation zum vorgegebenen Entwicklungsbranch ERR_BLOCKED_BY_ADMINISTRATOR. Direkter Git-/Odoo.sh-DNS fehlgeschlagen. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log verfügbar. Kein lokales Odoo/PostgreSQL.

## Neue Testabdeckung

Der vorhandene native Test TestSabCrossProjectAggregationPending.test_pending_cross_project_aggregation führt nach seiner Teil-/Restlieferung zwei weitere vollständige native Retouren-/Ersatzlieferungszyklen aus. Der bestehende KNOWN_FAIL-Nachweis darf erst nach diesen Assertions geloggt werden. Die bisherige Soll-Zeilenanzahl und alle bisherigen Assertions bleiben erhalten.

| Zustand | Nettoempfang P1/P2 | Reservierung P1/P2 | Frei |
|---|---:|---:|---:|
| Erst komplett geliefert | 11 / 4 | 6 / 4 | 5 |
| Retoure freier Mindestbestandsmenge aus P1 | 10 / 4 | 6 / 4 | 4 |
| Ersatzlieferung | 11 / 4 | 6 / 4 | 5 |
| Retoure reservierter Menge aus P2 | 11 / 3 | 6 / 3 | 5 |
| Ersatzlieferung | 11 / 4 | 6 / 4 | 5 |

Die erwartete Bestellmenge bleibt 15 Stück zu 20 EUR; weder Wiederherstellung noch Lieferung erzeugen eine Rechnung. Geprüft werden tatsächliche native Bewegungen, Projekt-/Verteileridentitäten, Nettoempfang je Bedarf, physischer Bestand, freie und reservierte Bestände, ein neuer ungebuchter Ersatzwareneingang, die operative Restbuchungsmaske und unveränderte Kostenreferenzen. Bestehende native Bewegungen werden nicht erneut geöffnet. Der separate 7→3-Test enthält bereits eine explizite Lieferantenrechnung mit Drei-Wege-Abgleich; kein zusätzlicher Buchhaltungsfixture in diesem Test.

Lokal wurde der neue Python-Methodenblock syntaktisch kompiliert und die synthetischen Mengenbilanzen unabhängig arithmetisch geprüft. Kein lokaler Odoo-Test; die neue native CI muss die Regression erst ausführen. Die Sollmengen sind keine bereits nachgewiesenen Ergebnisse.

## Konkrete operative Abhängigkeiten für die eigentliche Mehrfachallokation

Die folgenden Befunde stammen aus dem gelesenen Ausgangscode, nicht aus Vermutungen über historische Benutzerbelege:

- `sab_odoo_purchase_bridge_runtime.py`, `action_create_standard_purchase_orders`: je Bedarf ein Command.create, trotz gemeinsamer Lieferantenbestellung.
- `sab_purchase_material_allocation.py`, `_assert_allocations` / `_sab_create_singletons` / `_sab_sync_singletons`: die persistente Zuordnung verlangt exakt eine Zeile und setzt deren Menge mit der gesamten Bestellpositionsmenge gleich. `_sab_requirement_for_new_stock_move` gibt eine Einzelzuordnung zurück. Die vorhandenen unveränderlichen Ursprungsmengen und private Schreibgrenze müssen erhalten bleiben.
- `sab_native_purchase_material_validation.py`, `_assert_reciprocal_purchase_links` und `_requirement_display_quantities`: Mengenmehrfachbezug wird heute ausdrücklich abgewiesen.
- `sab_odoo_stock_bridge.py`, `_prepare_stock_move_vals`: die operative native Bewegung erhält nur einen Bedarf. Vorhandene Distinct-/Split-Hooks bewahren bereits die konkrete Bewegungsidentität; sie dürfen nicht abgeschaltet werden.
- `sab_odoo_purchase_project_status.py`, `_check_tracked_receipt_move` / `_native_line_quantities_in_uom` / `_reconciled_native_requirement_quantities`: Empfang einer Bestellposition wird gegen genau einen Bedarf geprüft bzw. diesem vollständig zugerechnet. Für eine Gruppenposition sind kommerzielle Gesamtmengen und je Bedarfsidentität verbuchte Bewegungsmengen getrennt auszuwerten.
- `sab_receipt_line_delete_fix.py`, `_sab_create_exact_recovery_moves` / `action_sab_recover_receipt`: Wiederherstellung erzeugt bzw. kontrolliert fehlende Mengen je Bestellposition. Die Wiederherstellung muss bei Gruppenpositionen anhand der tatsächlich fehlenden Allocation erfolgen, nicht über die erste Materialposition.
- `sab_odoo_purchase_bridge_runtime.py`, `_sab_sync_standard_requirement_states` und unlink; `sab_odoo_purchase_bridge.py`, button_cancel/unlink und gespeicherte Related-Felder: gemeinsame Position darf keine zweite Bedarfsidentität verlieren. Auch Mengen-/Preisänderung, Rechte, Ampel, Mindestbestandsabgleich, Zuordnungslisten, Zusatzmaterial und Rechnungsabgleich sind vor Aktivierung zusammenhängend zu prüfen.

Nächster konkreter Implementierungsschritt: neue kompatible Bestellgruppen mit persistenter Mengenzuordnung pro Bedarf und getrennten nativen Lagerbewegungen in einer Transaktion umsetzen; Alt-/Einzelzuordnungen unverändert belassen. Keine bloße PDF-Gruppierung oder Aufhebung der Singleton-Prüfungen ohne operative Integration. Anschließend beide unveränderten Soll-Zeilenanzahlen, die erweiterten Lebenszyklen und alle regulären nativen Regressionen nachweisen. Keine Produktivfreigabe.
