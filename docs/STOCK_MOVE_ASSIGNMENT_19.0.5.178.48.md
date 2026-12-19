# Native Lagerbewegungen: Zuordnung und wiederholte Kommissionierung – 19.0.5.178.48

Ausgang: 082b95f08756bd2f3e682dc72c4f164efde40966, nur agent/leitfaden-gesamtstand, 12.12.2026.

## Operative Korrektur

Odoo 19 stock.move._action_confirm nutzt standardmäßig merge=True. Die tatsächlich
gelesene Odoo-19-Methode _prepare_merge_moves_distinct_fields unterscheidet
native Produkte, Einheiten, Lagerwege und weitere Standardfelder; purchase_stock
ergänzt purchase_line_id. Bei interner SAB-P-Kommissionierung gibt es jedoch
keinen purchase_line_id. Die SAB-P-Material-/Projekt-/Paket-/Schrankzuordnung
war bisher kein eigenes Gruppierungsmerkmal. Auch die native Split-Vorbereitung
enthielt keinen expliziten Erhalt dieser vier copy=False-Felder.

Der bestehende native Merge-Hook unterscheidet jetzt diese vier SAB-P-Identitäten;
native Standardmerkmale bleiben erhalten. Die Split-Vorbereitung übernimmt die
vorhandene exakte Zuordnung. Gleichartige normale Bewegungen ohne Zuordnung
bleiben normal zusammenführbar. Gleiche Artikel in verschiedenen UVen bleiben
intern getrennte Lagerbewegungen, auch bei künftig gemeinsamer Bestellposition.
Keine Zusammenfassung von purchase.order.line in diesem Paket.

Bei erneutem Eintritt in die Kommissionierungsbrücke prüft ein vollständiges
Release/Issue-Paar die Identität, Bewegungsart, Menge, Einheit, Produkt und
Projekt. Ein bereits gebuchtes korrektes Paar ist abgeschlossen, auch wenn
keine Reservierung mehr vorhanden ist. Unvollständige oder widersprüchliche
Paare werden nicht nachträglich repariert; sie werden abgewiesen. Keine
Änderung von Bestell-, Rechnungs-, Lager- oder Angebotsgeschichte.

## Prüfungen

19 isolierte lokale Prüfungen der tatsächlichen neuen Methodenausschnitte
mit AST-Harness erfolgreich. Übertragene Test-/Methodenausschnitte wurden
gegen den lokal geprüften Text abgeglichen. Der unveränderte Ausgangsausschnitt
der Kommissionierung stimmt mit dem gelesenen GitHub-Quelltext überein.
Auf dem Ausgangscode: 13 Failures und 2 Errors im gleichen isolierten
Testaufbau (fehlende Merge-/Split-Zuordnung, fehlende Replay-Prüfung).
Kein Nachweis eines realen Odoo-Mehrfachbuchungsfehlers allein aus dem Harness;
insbesondere ist der bestehende Create-Helper selbst teilweise idempotent.
Die neue native Testauswahl enthält zwei zusätzliche Fälle: Teil- und
Restwareneingang mit erhaltener Zuordnung und zweifacher Replay-Prüfung,
sowie echte Kommissionierung desselben Produkts (UV1=2, UV3=3).
Syntax der lokalen Kandidatenausschnitte und Tests geprüft; vollständige
Modulsyntax und reale Odoo-Integration müssen die neue CI nachweisen.

Ausgangs-CI 48971557974 / 48971557984 abgeschlossen/success:
775 von 778 Python-Tests bestanden (3 übersprungen), 322 native Odoo-Tests
0 Fehler/Failures, 5 PostgreSQL-Tests bestanden, 2 Mindestbestandsproben
bestanden. Native separate Aggregationsprobe weiterhin KNOWN_FAIL_7_INSTEAD_OF_3.
Beide neuen Retourentests der Ausgangsversion wurden im Integrationslog gestartet.
Neue CI separat prüfen.

## Grenzen

Direktes Git und curl/DNS ohne Verbindung; GitHub-API verfügbar. Isolierter
lokaler Methodenausschnitt-Arbeitsstand, kein vollständiger lokaler Checkout.
Chromium 144 mit Playwright gestartet; Odoo.sh-Navigation
ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung/Build-ID/Logs
nachgewiesen; kein Odoo.sh-Commitstatus auf Ausgangs-SHA. Kein lokaler
Odoo/PostgreSQL-Server. Frühere parallele Entwicklungsautomation deaktiviert.
Keine Produktivdaten, kein Merge/Force-Push, keine historischen Schreibkorrekturen.
Fachentscheidung: ein korrektes gebuchtes Paar ist terminal; eine unvollständige
Historie bleibt absichtlich gesperrt statt stillschweigend korrigiert.
Nur eine gemeinsame native Bestellposition mit vollständiger Mengenallokation,
Kommissionierung, Retouren und Rechnungsabgleich kann den offenen 7-zu-3-Sollfall
abnehmen. Diese Abnahme ist noch offen.
