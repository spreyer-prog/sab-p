# Mindestbestandsplanung – offene native Bestellentwürfe (19.0.5.160.0)

Stand 09.12.2026, Ausgangscommit d95cc640c2dd6be081709e63bb85bde8dd07817a, nur agent/leitfaden-gesamtstand.

Offene native Bestellentwürfe (draft, sent, to approve) sind bereits geplante
Bestellmengen, aber noch keine gesicherten physischen Zugänge. Der private,
rein lesende Adapter read_native_rfq_commitments liefert deshalb eigene
RFQCommitment-Datensätze, nicht Incoming. Identität ist die native Bestellzeile
mit Bestellkopf und gegebenenfalls eindeutig verknüpftem SAB-P-Bedarf. Firma,
Lager, Artikelvariante und Referenzeinheit werden explizit geprüft. Der Adapter
erfasst auch reguläre native Einkaufsentwürfe ohne SAB-P-Bedarf. Keine
Doppelzählung von Bestellzeilen oder Bedarfsbindungen; bereits physisch wirksame
Belege sind nicht als Entwurf zu interpretieren. Die Mengenumrechnung erfolgt
exakt. Direktlieferungen, mehrstufige Wege und widersprüchliche Zuordnungen
werden nicht als freie Bestandszugänge gewertet. Keine pauschale sudo-Nutzung.

Der Adapter wird noch nicht im operativen Bestellvorgang aufgerufen.
Unbestellte Materialanforderungen haben im geprüften Basismodell keine
persistente Lagerzuordnung. Eine Lagerzuordnung aus env.company oder einem
zufälligen Standardlager wäre fachlich falsch. Im Standardbrückenpfad wird
die Bestellfirma/Lieferart teilweise über Odoo-Defaults bestimmt. Vor der
Aktivierung muss der tatsächliche Lieferweg für unbestellte Bedarfe explizit
und revisionssicher festgelegt werden; auch die Umrechnung von Bedarfseinheit
in Bestelleinheit ist im tatsächlichen Erzeugungspfad zu prüfen. Sichtbarkeit
unter Record Rules beweist keine vollständige Bestandsaufnahme. Entwürfe
dürfen nicht den physischen Fehlbestand oder die Reservierung reduzieren.
Historische Spiegel, Mehrstufenwege, vollständige Bestands-/Bedarfssnapshots
und gemeinsame transaktionssichere Sperren bleiben offen.

## Nachweis

Beide Workflows der Ausgangsversion 19.0.5.159.0 sind erfolgreich:
https://github.com/spreyer-prog/sab-p/actions/runs/48288000509
und https://github.com/spreyer-prog/sab-p/actions/runs/48288000478 .
GitHub meldet für diese SHA keine Odoo.sh-Statusmeldung. Keine authentifizierte
Odoo.sh-Sitzung oder lokale Odoo-Datenbank in diesem Lauf verfügbar.
11 isolierte ORM-Double-Tests und Python-Syntax der neuen Dateien lokal
bestanden; die lokale Kopie enthält die unveränderten benötigten Primitiven
aus dem vorherigen Planer. Geprüfte Git-Blobs:
11c96d82a4b9b6b8bbd9c8416553d0fa9ccdca67,
64890223ab7f4e7fddd3e5fe5eb086f4e0acc6a7.
Eine neue echte Odoo-Regression im bereits ausgewählten
TestSabStandardPurchaseBridge prüft den Übergang vom Entwurf zum physischen
Wareneingang ohne Doppelzählung. Ausführung im neuen Community-Lauf und
Odoo.sh-Nachweis noch offen. Keine Änderung an bestehenden Bestell-,
Reservierungs-, Ampel- oder Freigabepfaden.
