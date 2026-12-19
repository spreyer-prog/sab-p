# Lieferantenretouren: Rollen- und Rechnungsgrenze aus belegter Herkunft (19.0.5.178.202)

19.12.2026, Ausgangs-SHA `47e5f608a45c7a99c311c56ab794ccea56377f38`. Nur Entwicklungsbranch agent/leitfaden-gesamtstand.

## Ausgangsnachweis

[Schnelltests 50472889296](https://github.com/spreyer-prog/sab-p/actions/runs/50472889296) und [Community 50472889245](https://github.com/spreyer-prog/sab-p/actions/runs/50472889245) completed/success. Gelesene tatsächliche Jobs 155737763427, 155737763697, 155737763521: 1724 isolierte Python-Prüfungen OK, 21 JavaScript-Prüfungen, 421 native Odoo-Tests, 8 PostgreSQL-Tests, vier reale ORM-Parallelszenarien, zwei Mindestbestandsproben und Community-Matrix-GUI bestanden. Beide separaten Aggregationsdiagnosen bleiben KNOWN_FAIL_7_INSTEAD_OF_3 bzw. KNOWN_FAIL_2_INSTEAD_OF_1.

## Operative Korrektur

Die vorhandene Buchungsrollenprüfung orientierte sich am gespeicherten SAB-P-Picking-Marker, der aus direkt verknüpften Bestellzeilen berechnet wird. Die bereits vorhandene native Retourenregression entfernt ausdrücklich vor Buchung den direkten purchase_line_id und stellt ihn erst im Finalisierungspfad aus der Originalbewegung wieder her. In dieser Zwischenphase darf die SAB-P-Rollengrenze nicht entfallen. Die Wareneingangs-Rechnungsgrenze galt außerdem nur für eingehende Pickings, nicht für Lieferantenretouren.

Beide bestehenden Buchungsgrenzen verwenden nun zusätzlich eine gemeinsame, rein lesende Herkunftserkennung für offene Bewegungen mit Lieferantenendpunkt und SAB-P-Bestellbezug über die direkte Zeile oder die Kette der ursprünglichen Retourenbewegungen. Die Prüfung verwendet erhöhte Leserechte nur für einen Boolean, gibt keine Bestellinformationen aus und erteilt keine Buchungsrechte. Keine Änderung der Allokation, der Bestell-/Lagerbuchung, der historischen Bewegungen oder der ACLs. Kundenlieferungen und interne Transfers ohne diese Herkunft bleiben unverändert. Kein Eingangsrechnungs-/Gutschriftenentwurf aus einer geschützten Retourenbuchung; separate Rechnungsaktion und Lagerbewertungsbuchung bleiben möglich.

## Tests und Grenzen

18 isolierte Tests der beiden tatsächlichen Kandidatenmodelle mit Testdoppeln bestanden; 10 Assertions/Subtests des neuen Szenarios scheitern mit den Ausgangsmethoden. Python-Syntax der vier lokalen Modell-/Testdateien geprüft. Native bestehende Retourenregression erweitert: unberechtigte native Lagerrolle, bewusst fehlender Direktlink, simulierte automatische Gutschrift in beiden nativen Picking-Einstiegen, anschließend unveränderte berechtigte Retoure. Kein lokaler Odoo-/PostgreSQL-Test; neue Community-CI und Enterprise-/GUI-Nachweis noch offen.

GitHub-API verfügbar, direkter Git-/Odoo.sh-DNS fehlgeschlagen. Chromium 144 tatsächlich gestartet, nach 12 Sekunden ohne DOM beendet. Keine authentifizierte Odoo.sh-Sitzung, Build-ID, install.log oder odoo.log. Aktiver PR #1 verweist auf Ausgangs-SHA; nicht gemergt. Keine parallele Schreibänderung festgestellt; ein fremder privater Arbeitsstand ist nicht einsehbar. Keine zusätzliche Automation, kein Force-Push, keine Produktivdaten. Die vollständige Mehrfachallokation/Bestellaggregation sowie die revisionsübergreifende Abrechnungsgrundlage bleiben offen. Dieses Paket behebt eine unabhängige operative Retourengrenze, nicht die Aggregationsarchitektur.
