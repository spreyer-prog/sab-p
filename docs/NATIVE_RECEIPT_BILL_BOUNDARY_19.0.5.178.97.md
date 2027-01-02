# Wareneingang ohne Rechnung – 19.0.5.178.97

Ausgang: `afcba4c9c103e0ec4a10d4e12f49955c00ab0771`, Version 19.0.5.178.96.
GitHub Schnelltests 49302669478 und Community 49302669512 abgeschlossen/success.
Tatsächlich gelesene Logs: 1135 isolierte Python-Prüfungen (6 übersprungen),
363 native Tests ohne Fehler, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS.
Separate native Aggregationsdiagnose weiterhin KNOWN_FAIL_7_INSTEAD_OF_3
(Job 151698787996); der grüne Workflow ist kein Aggregationsnachweis.

## Operative Änderung zu Benutzerpunkt 3

Die direkte SAB-P-Erfassungsmaske prüfte bereits unveränderte Rechnungslinks
nach der Buchung. Im nativen Stock-Picking-Pfad gab es dagegen keine
explizite Grenze gegen eine zusätzliche automatische Rechnung aus einem
geerbten Buchungshook. Es wurde kein tatsächlicher historischer automatischer
Rechnungsfall nachgewiesen; dies ist eine zusätzliche serverseitige Absicherung
der ausdrücklich geforderten Trennung.

Neue spät geladene Modellerweiterung: offene SAB-P-Lieferanteneingänge
aktivieren während button_validate und _action_done einen serverseitigen,
aufruflokalen ContextVar-Schutz. purchase.order.action_create_invoice und
account.move.create für in_invoice, in_refund, in_receipt sind in diesem
Aufruf gesperrt, auch bei sudo und ohne vertrauenswürdige RPC-Kontextflags.
Nachgelagerte ORM-Defaults werden im Savepoint geprüft. Normale
Bestandsbewertungsbuchungen vom Typ entry, gewöhnliche Transfers und
separat ausgeführte Rechnungsaktionen bleiben zulässig. Keine Änderung
an Rechnungszuordnungen, Drei-Wege-Abgleich, bestehenden Belegen oder
Stammdaten. Bei einem gemischten nativen Buchungsaufruf mit einem geschützten
Eingang gilt die Sperre während des gesamten Aufrufs. Asynchrone oder
unabhängige Fremdmodule sind nicht durch den aufruflokalen Schutz abgedeckt.

Lokal: acht isolierte Tests der tatsächlichen neuen Modellmethoden,
Python-Syntax von Modell und Test bestanden. Beide lokal geprüften Dateien
als Git-Blobs mit SHA-Abgleich veröffentlicht. Eine neue native Regression
simuliert automatische Rechnungsversuche (direkte ORM-Anlage mit sudo,
separate Bestellaktion) an beiden Buchungsgrenzen und prüft anschließend
unveränderten Eingang und normalen Wareneingang. Native Ausführung des
Kandidaten, Enterprise-Bewertungsbuchungen, effektive Enterprise-Ansicht
und GUI-/Rollenabnahme bleiben bis zum nachgewiesenen Testlauf offen.

Kein lokales Odoo/Checkout; isolierte SHA-basierte Bearbeitung.
DNS-Auflösung für www.odoo.sh und github.com ohne Ergebnis; Chromium
verfügbar, kein nutzbarer authentifizierter Odoo.sh-Zugang oder Build-/Lognachweis.
Kein Merge, keine historische oder produktive Datenänderung.
Nächster Schwerpunkt bleibt die native Projektaggregation mit
mengenbezogener Mehrfachzuordnung (Punkte 2/7), daneben Punkt 5 und
revisionsübergreifende Fakturierung. Keine vollständige Abnahme.
