# Vom Angebot zur XRechnung

SAB-P Suite 19.0.5.178.412 · 27.12.2026 · Entwicklungszweig `agent/leitfaden-gesamtstand` · Erstfassung `a5ad1783`

## Wiederholbare Prüfung

Die vier Methoden der Klasse `TestMaterialControl` laufen über die bestehende Odoo-19-Integration. Zum gezielten Wiederholen ausschließlich eine frische, leere Testdatenbank mit Testfirmen verwenden. Keine Produktivkopie und keine Versanddienste verbinden. Den Datenbanknamen und die beiden Addon-Pfade für die isolierte Installation setzen. Die Tests erzeugen ihre Datensätze innerhalb zurückgerollter Testtransaktionen.

```bash
odoo -d sab_disposable_xrechnung -i sab_project --without-demo=all \
  --addons-path="$SAB_ADDONS,$ODOO_ADDONS" --stop-after-init --max-cron-threads=0 \
  --test-tags '/sab_project:TestMaterialControl.test_quote_to_commissioned_output_xrechnung,/sab_project:TestMaterialControl.test_ntg_partial_multi_cabinet_delivery_to_posted_final,/sab_project:TestMaterialControl.test_sab_cabinet_delivery_without_ntg_to_standard_xrechnung,/sab_project:TestMaterialControl.test_sab_cabinet_delivery_after_ntg_no_bill_to_picking_xrechnung'
```

Alle vier Methodennamen müssen im Startprotokoll stehen. Am Ende müssen vier Tests ohne Fehler oder Auslassung gemeldet werden. Ein erfolgreicher Modulstart allein genügt nicht.

## Ablauf und Sollwerte

1. **Gesamtlieferung mit Nachtrag.** Schaltplanangebot erstellen, freigeben, bestätigen und die Einzelstücklisten erzeugen. UV1 und UV2 erhalten je sechs Teile. Die Technik gibt die zusammengefasste Stückliste frei. Für UV1 zwei Zusatzteile mit 17 Euro Netto-EK aufnehmen, kalkulieren und als beauftragt dokumentieren. Angebot und Technik behalten 120 Euro Material-EK. Der aktuelle Wert beträgt 154 Euro. In eine Lieferantenbestellung kommen zwölf gleiche Teile und zwei Zusatzteile.
2. **Lager und Fertigung.** Nur die Versandbestätigung der Bestellung wird simuliert. Vier Grundteile und beide Zusatzteile annehmen, dann acht Grundteile. Sechs und anschließend 14 reservierte Teile erwarten. Der Druckaufruf der Kommissionierliste darf nichts ausbuchen. Die Lagerbuchung muss exakt den drei Bedarfen entsprechen. Schritte abschließen, je Verteiler eine Stunde bestätigen, belegte Kosten einschließlich Hilfsmaterial prüfen. Beide Fertigprodukte ohne Inventurersatz genau einmal einlagern.
3. **Auslieferung und Rechnung.** Auswahl eines und beider Fertigungsaufträge prüfen. Vor Buchung des Warenausgangs die Rechnung verweigern. Nach Buchung die Vertragszeilen und nur den genehmigten Nachtrag einmal abrechnen. Gebuchte Rechnung im manuellen Ausgabemodus in UBL umwandeln, als XML an den Beleg hängen und auslesen. Keine E-Mail, kein Peppol-Versand.
4. **Getrennte Auslieferung.** Drei Verteiler mit separat vorbereitetem Testbestand. Zuerst UV1 und UV3 liefern, UV2 samt Nachtrag offen lassen. Vorzeitige Schlussrechnung und veraltete Auswahl sperren. Nur UV1 und UV3 fakturieren. Eine geänderte Menge, ein falscher Positionstext (UV10 statt UV1), ein fehlendes Lieferdatum, manuell veränderte Steuern und eine offene Rücknahme müssen die Buchung sperren. Direkte Statusänderung ebenfalls abweisen. Zwei Tage später nur UV2 samt Nachtrag abrechnen. Ausschließlich dieser Liefertag gehört auf die Restrechnung. Ein falsch gesetzter erster Liefertag und eine manuelle Steueränderung müssen auch hier zur Sperre führen. Wiederholte Aufrufe dürfen keine zweite Rechnung erzeugen.
5. **Ohne Nachtrag.** Einen Verteiler mit vorbereitetem Testbestand über den regulären Odoo-Rechnungsassistenten abrechnen. Die zweite Fakturierung über den Lieferschein sperren. Der Käufer hat hier eine USt-ID.
6. **Nachtrag ohne Berechnung.** Den Mehrbedarf begründet intern übernehmen. Die Nachtragshistorie bleibt erhalten. Der Lieferschein zeigt die normale Rechnungsaktion und umfasst ausschließlich den beauftragten Wert. Die Nachtragsrechnung bleibt gesperrt. Der Käufer hat auch hier eine USt-ID. Im Hauptauftrag und bei den getrennten Lieferungen besitzt er keine.

## Geprüfte XML-Daten

Die Tests vergleichen das XRechnung-Profil, Belegnummer und Datum, tatsächliches Lieferdatum, Käuferreferenz, Adressen, elektronische Kennungen, Steuerkennungen, Mengen, Positionswerte, Steuer, Währung und Zahlbetrag mit den Rechnungsdaten. Im Gesamtlauf werden die Verteilertexte einschließlich des Nachtrags geprüft. Die fünf XML-Dateien wurden außerdem lokal außerhalb der CI mit UBL 2.1 XSD, CEN EN 16931 v1.3.16 und XRechnung 3.0.2 Schematron v2.6.0 geprüft. Die Prüfungen meldeten keine Fehler oder Hinweise. Ein absichtlich verdoppeltes ID-Element wurde abgewiesen. Die Regelprüfung ist keine Empfangsbestätigung und kein Lauf des vollständigen KoSIT-Validators.

| Testrechnung in EUR | Netto | USt | Brutto |
| --- | ---: | ---: | ---: |
| Gesamtlieferung UV1 und UV2 mit Nachtrag bei UV1 | 355,72 | 67,59 | 423,31 |
| Erste Lieferung UV1 und UV3 | 193,32 | 36,73 | 230,05 |
| Restlieferung UV2 mit Nachtrag | 252,62 | 48,00 | 300,62 |
| Einzelauftrag ohne Nachtrag | 96,66 | 18,37 | 115,03 |
| Einzelauftrag mit intern übernommenem Nachtrag | 96,66 | 18,37 | 115,03 |

## Korrekturen und Grenzen

- Der ursprüngliche Export enthielt zweimal den Text „Material“. Die Rechnungspositionen tragen jetzt ihre jeweilige Verteilerbezeichnung. Eine eindeutige gebuchte Lieferung liefert das Datum.
- Der native Export erzeugte bei einem Käufer ohne Steuer-ID einen leeren Steuerblock. Die Korrektur entfernt bei SAB-P nur den unvollständigen Block zur elektronischen Adresskennung. Vorhandene Steuer-IDs bleiben erhalten. Im Kontrolllauf war zuvor UBL-SR-53 verletzt.
- Die Abrechnung je Lieferschein bezieht sich auf ganze Verteiler. Wenn ein Verteiler auf mehrere Belege aufgeteilt ist oder die aktuelle Teillieferung selbst einen Nachtrag enthält, bleibt die automatische Zuordnung gesperrt. Die bestehende Nachtrags- und Schlussrechnungsprüfung bleibt wirksam.
- Das Prüfprojekt belegt den Ablauf mit synthetischen Testdaten in Odoo 19 Community und PostgreSQL. Die lokale Datenbank meldete beim Anlegen die nicht verfügbare optionale Erweiterung pg_trgm. Der Abgleich des Odoo.sh-Builds, die praktische Abnahme mit getrennten Mitarbeiterrollen, echte Empfängerdaten und die physische Druckausgabe sind davon getrennt.
