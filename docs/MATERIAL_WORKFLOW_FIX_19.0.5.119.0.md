# Materialworkflow-Korrektur – 19.0.5.119.0

Stand: 07.12.2026. Entwicklung ausschließlich auf `agent/leitfaden-gesamtstand`, aufbauend auf `151624f50476325b516559f09c45c0c6e7352758` / Version `19.0.5.118.0`.

Der verbindliche Ablauf bleibt: **Angebot → Technik bearbeitet und gibt frei → Einkauf bearbeitet und optimiert → Bestellung.** Die Produktivübernahme und ein Merge nach `main` sind nicht Teil dieses Pakets.

## Anlass und belegter Fehlerstand

Das übergebene Odoo.sh-Protokoll `Eingefügter Text(2).txt` betrifft Build `43465180`. Es meldet am 07.12.2026 um 12:20 Uhr Europe/Berlin **3 fehlgeschlagene Tests und 6 Fehler bei 150 gemeldeten Tests**, anschließend Prozessende mit Fehlercode 1. Nach Erreichen der Fehlergrenze wurden weitere Tests übersprungen. Die spätere Demo-Ladephase ist kein erfolgreicher Wiederholungstest.

Der Ausschnitt beginnt erst kurz vor Test 40. Sichtbar sind der fehlgeschlagene Nullpreis-Bestelltest 50 und alle sechs Fehler in der Lieferantenauswahl-Testdatei. Zwei frühere Fehlerberichte fehlen. Ein Git-SHA ist im Text nicht angegeben; Testnamen und Quellzeilen entsprechen dem neuen Materialworkflow-Paket. Die Datei belegt deshalb einen realen fehlerhaften Build, aber keine exakte Git-SHA-Zuordnung.

Der ebenfalls geprüfte ältere Text `Eingefügter Text(1).txt` gehört zu Build `43451991` und meldet dort 0 Fehler bei 368 Tests. Dieses ältere Ergebnis ersetzt weder die fehlenden Meldungen noch die Abnahme des aktuellen Codes.

## Korrekturen im Anwendungscode

### Einheitlicher nativer Bestellweg

Der sichtbare Bestellknopf der neuen Artikelübersicht rief bisher den alten `action_create_purchase_orders()`-Pfad auf. Dieser erzeugte `sab.purchase.order`, während die Bedarfsdetailansicht bereits native `purchase.order`-Datensätze erzeugte. Damit führten zwei Bedienwege desselben neuen Materialprozesses zu unterschiedlichen Bestellarten.

- Die Artikelübersicht verwendet jetzt unmittelbar die native Bestellerzeugung mit vorgeschalteter Lieferantenauswahl.
- Der allgemeine Bestelleinstieg leitet Auswahlen mit mindestens einer neuen, schrankbezogenen Beschaffungsposition ebenfalls auf diesen nativen Weg um.
- Eine gemischte Auswahl aus neuem Beschaffungsprozess und Altbestand bleibt vollständig zusammen. Lieferantenprüfung und Bestellerzeugung erfolgen für alle gewählten offenen Positionen; es werden keine Teilmengen stillschweigend ausgelassen.
- Ausschließlich alte Auswahlen bleiben auf dem bisherigen Altprozess. Bestehende alte Bestellungen und ihre Verknüpfungen werden nicht umgeschrieben.
- Ein neuer oder mehrdeutiger Lieferant öffnet weiterhin zuerst den gespeicherten Lieferantendialog. Vor dessen Bestätigung entstehen weder Bestellungen noch geänderte Materialkosten.
- Ein ausdrücklich bestätigter Material-EK von 0 bleibt in der nativen Bestellung 0. Der Lieferantenlistenpreis darf diesen Wert nicht durch einen Fallback ersetzen.

Die Tests 28 und 38 enthalten denselben alten Einstieg wie der sichtbare fehlgeschlagene Test 50. Dies erklärt aus dem Code drei mögliche Assertion-Fehler. Die Zuordnung von 28 und 38 zu den zwei fehlenden Protokollmeldungen bleibt bis zum vollständigen Log eine begründete Erklärung und wird nicht als gelesener Logbefund dargestellt.

### Kostenreferenzen je Schrank in der Lieferantenauswahl

Fehlten historische Positionsdaten eines Schranks, verbarg der Lieferantendialog bisher auch die bekannten Referenzen anderer Schränke desselben Pakets. Der Dialog verwendet nun den Quellschrank der jeweiligen Position. Dessen Identität stammt aus den beim Öffnen gespeicherten Ursprungsdaten.

| Fall | Anzeige |
| --- | --- |
| Bekannte Position in einem Schrank mit vollständiger Historie | Angebots- und Technikreferenz bleiben sichtbar, auch wenn ein anderer Schrank keine Historie hat. |
| Erst in der Technik ergänzte Position, ursprüngliches Angebot vollständig erfasst | Angebotsbasis ist bekannt und beträgt 0; die Technikbasis bleibt separat erhalten. |
| Historische Daten oder zugehöriger Quellschrank fehlen | Referenz bleibt unbekannt; daraus entsteht keine behauptete Ersparnis. |

Die ursprüngliche Menge und der bisherige Material-EK bleiben die beim Öffnen gespeicherten Werte. Vorschau und Vergleich ändern weder Stücklisten noch Reservierungen oder Auditprotokolle.

## Korrekturen der Odoo-Tests

Odoos `TransactionCase.assertRaises` prüft die erwartete Ausnahme intern mit `issubclass`. Die bisher übergebene Kombination `(AccessError, ValidationError)` ist daher nicht zulässig und verursacht bereits beim Eintritt in die Fehlerprüfung einen `TypeError`.

Die Tests erwarten nun die tatsächlich vorgesehene einzelne Ausnahme: `AccessError` bei direkter unerlaubter Erzeugung einer Auswahlposition; `ValidationError` beim Überschreiben ihrer Identität, ihrer Ursprungsdaten oder bei gefälschten Kontextvorgaben. Der Schutz wird weiterhin geprüft und nicht entfernt. Odoos eigener Savepoint wird verwendet.

Der Lieferantentest setzt außerdem den bereits geöffneten Dialog über dessen `res_id` fort. Beim gezielten Produktwechsel über ORM wird der alte Lieferantenartikel ausdrücklich geleert, weil ein direktes ORM-Schreiben kein Formular-Onchange auslöst. So erreicht der Test tatsächlich die beabsichtigte Prüfung eines inzwischen veralteten Dialogs.

Zusätzlich wird der Bestellknopf mit einem reinen Einkaufsbenutzer ohne allgemeine Leserechte auf Verkaufsaufträge geprüft. Neue Fälle behandeln den Bestelldialog aus der Artikelübersicht, die vollständige gemischte Auswahl und die Kostenreferenzen eines Pakets mit nur teilweise bekannter Historie.

## Prüfstand

Erfolgreich lokal ausgeführt:

- **101 isolierte Python-Tests** für Berechnungen und vorhandene Regressionen.
- **8 Node-Tests** und **32 weitere isolierte Frontend-Prüfungen**.
- Python-Kompilierung und `git diff --check`.
- Import von SAB-P und **31 Abhängigkeiten** mit dem offiziellen Odoo-19-Modullader.
- Zusammensetzen von **11 Erweiterungen des Stücklistenformulars** mit Odoos offizieller View-Vererbungsfunktion.

Die drei fokussierten Odoo-Testdateien enthalten jetzt **88 Testmethoden**: 69 Materialworkflow, 2 Bestellsperren und 17 Lieferantenauswahl. Sie sind für den echten Odoo-Lauf vorbereitet, wurden hier aber **nicht gegen eine Datenbank ausgeführt**. Die isolierten Prüfungen bestätigen diese Datenbanktests nicht.

Der bereits versuchte lokale PostgreSQL-Start scheiterte am Anlegen seines privaten Unix-Sockets (`Operation not permitted`). Ein erneuter Versuch oder ein Zugriff auf eine externe beziehungsweise produktive Datenbank erfolgte nicht. Der Import prüft keinen Registryaufbau, kein Upgrade und keine effektiven Benutzerregeln in einer laufenden Datenbank.

Reproduzierbare lokale Schnellprüfungen:

```bash
python3 -m compileall -q addons/sab_project
python3 -m unittest discover -s addons/sab_project/tools -p 'test_*.py' -v
node addons/sab_project/tools/test_offer_draft_refresh.mjs
node addons/sab_project/tools/test_position_dialog.mjs
git diff --check
```

## Nächster Abnahmenachweis

Nach dem gemeinsamen Push den exakten Korrekturcommit mit dessen eigenem GitHub-Actions-Lauf und einem neuen vollständigen Odoo.sh-Lauf abgleichen. Für Build `43465180` ist zusätzlich die vollständige `install.log` angefordert, damit die beiden früheren Fehlermeldungen zugeordnet werden können. Ihre Beschaffung blockiert die bereits möglichen Korrekturen nicht.

Bis ein erfolgreicher vollständiger Odoo.sh-Lauf für den neuen Commit vorliegt, bleibt die Integration **offen**. Die selbstständige Weiterentwicklung und gebündelte Veröffentlichung auf dem Entwicklungsbranch sind weiterhin autorisiert.
