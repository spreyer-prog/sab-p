# Mindestbestandsplanung – historische Reservierungsprüfung 19.0.5.163.0

09.12.2026. Ausgangs-HEAD a03b1bdcd81cc3611e038adc074224201b98c2be; ausschließlich agent/leitfaden-gesamtstand.

Die bestehenden SAB-P-Reservierungsbuchungen haben keine explizite Lager-
oder Firmenzuordnung. Eine spätere Bestellung belegt nicht den ursprünglichen
Lagerort einer Reservierung. Der bestehende globale Produktbestand und die
Nettoreservierung dürfen nicht ungeprüft einem einzelnen Lager zugeordnet werden.

Der neue rein lesende Diagnoseadapter read_legacy_reservation_audit erfasst
sichtbare reserve/release-Buchungen je ausgewählter Produktvariante, einschließlich
Altprodukt-Relationen. Die historische Bedarfs-ID und Einheit bleiben getrennt;
abweichende Einheiten und unterschiedliche Bedarfe werden nie saldiert.
Anonyme Buchungen werden einzeln aufgeführt, negative und Nullsalden bleiben
sichtbar. Widersprüchliche Produktlinks, doppelte Bewegungen und ungültige
Mengen werden abgewiesen. Die Rechnung verwendet exakte Brüche.
Keine pauschale sudo-Nutzung, keine Datenänderungen oder Lagerannahmen.

Die Prüfung ist bewusst keine Bestandsberechnung, keine Zuordnung und keine
Freigabe. Unter Record Rules können Zeilen fehlen; selbst ein Nullsaldo beweist
weder eine vollständige Historie noch eine eindeutige Lagerherkunft. Es erfolgt
kein Zugriff auf Produktivdaten. Der Adapter ist noch nicht operativ verbunden.

## Nachweis
Ausgangsversion 19.0.5.162.0: beide GitHub-Workflows erfolgreich:
https://github.com/spreyer-prog/sab-p/actions/runs/48309818980
und https://github.com/spreyer-prog/sab-p/actions/runs/48309819023 .
Kein GitHub-Odoo.sh-Commitstatus. Keine authentifizierte Odoo.sh-Sitzung
oder lokale Odoo-Datenbank in diesem Lauf. Zehn isolierte Tests mit
ORM-Doubles und Python-Syntaxprüfung der beiden neuen Python-Dateien bestanden.
Lokale getestete Blob-SHAs:
a51262c0672a884b42b8cc9480ce98de8ca0dbff,
ef22f3b7521abc0c046be61e53b63df691e33a73.
Neue Community-CI und Odoo.sh-Abnahme separat nachweisen.

## Nächster Schritt
Explizite, geschützte persistente Lagerzuordnung für neue, noch ungebundene
Bedarfe, nach vollständiger Historienprüfung unter gemeinsamen Sperren.
Neue Reservierungen müssen denselben Lager-Geltungsbereich wie die Bestellung
verwenden; unbekannte alte Buchungen bleiben unverändert und sperren eine
automatische Zuordnung, bis die tatsächliche Herkunft nachgewiesen wurde.
Native Quant-Reservierungen und logische SAB-P-Reservierungen sind vor der
Verrechnung zu unterscheiden, damit keine Doppelabzüge entstehen.
Keine Änderung an Angebotssnapshots, Technikfreigabe, Artikelampel,
Bestell-/Lagerhistorie oder Lieferantendialog.
