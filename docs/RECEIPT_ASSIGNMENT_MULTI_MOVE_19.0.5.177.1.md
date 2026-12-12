# Projektzuordnung bei mehreren Wareneingangsbewegungen – 10.12.2026

Ausgangs-SHA `516190512c1b4328bdfc77a0b5661c341632d3c6`, ausschließlich Entwicklungsbranch
`agent/leitfaden-gesamtstand`; Patch `19.0.5.177.1`.

## Verifizierter Ausgangsbefund

[GitHub-Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48483110459)
und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48483110493)
sind abgeschlossen/success. Gelesene Logs bestätigen 496 isolierte Python-Tests
und 254 echte Odoo-Tests (alle 254 Zielmethoden gestartet; 0 Failures/Errors)
sowie fünf PostgreSQL-Paralleltests erfolgreich. Die getrennte Odoo-Probe
reproduziert am 10.12.2026 06:57:34/35 MEZ in beiden Sollfällen tatsächlich
20 statt 15 Stück (2 Failures, 0 Errors). Kein bestandener Mindestbestandstest.
Odoo.sh in diesem Lauf nicht erreichbar (keine Browsersteuerung; DNS-Fehler),
keine lokale Odoo-/PostgreSQL-Laufzeit. Letzter übergebener direkter Buildnachweis
43715512 gehört zu Version 176 und nicht zum jetzigen SHA.

## Abgegrenzte operative Korrektur

Die aktuelle Projektzuordnungsliste berechnet bei jeder Bewegung erneut die
bereits in der Datenbank gespeicherte Projektmenge. Noch nicht gespeicherte
Command.create-Zeilen desselben Wareneingangs werden dabei nicht berücksichtigt.
Bei Bedarf 6 und zwei Bewegungen zu je 4 werden so 8 statt 6 Stück als
Projektmaterial angezeigt und 0 statt 2 Stück als freier Lagerbestand.
Nach einer früheren Teillieferung von 2 und zwei weiteren Bewegungen zu je 3
tritt dieselbe Überzuordnung auf.

Die tatsächliche Zuordnungsliste verbraucht nun einen einmalig ermittelten
Rest je Materialbedarf über alle Bewegungen desselben Wareneingangs; Reihenfolge
nach Bewegungs-ID. Jede Zeile erhält die Menge bis zum verbleibenden Bedarf;
die Differenz wird wie bisher als freier Lageranteil ausgewiesen.
Keine Änderung an physischen Buchungen, Bestellmengen, Reservierungslogik,
Altlisten, Angebots-/Technikwerten oder Druckvorlagen. Das Paket korrigiert
ausschließlich die Neuanlage der Zuordnungsliste innerhalb eines Wareneingangs.
Die allgemeine Abstimmung bereits früher reservierter oder retournierter Mengen
und gleichzeitiger Wareneingänge ist nicht Bestandteil dieser Korrektur.

## Prüfungen

Sechs isolierte Prüfungen des neuen Methodenkörpers mit Lesedoubles lokal
erfolgreich; bisheriges Rechenverhalten separat reproduziert. Syntax des
Methodenkörpers und der zwei neuen Odoo-Methodenauszüge lokal kompiliert.
Die isolierten Prüfungen werden durch die vorhandene unittest-discovery
am tatsächlich veröffentlichten Quelltext wiederholt.
Zwei neue echte Odoo-Regressionen in der bereits verpflichtend ausgewählten
Klasse TestSabStandardStockUomBridge: 4+4 Stück bei Bedarf 6, sowie nach 2
Stück Teilwareneingang 3+3 Stück. Beide prüfen echte Lagerbewegungen,
Projekt-/Lageranteile, unveränderte Preisbasis und frühere Liste bzw.
Wiederholungsaufruf. Die Ausführung dieser beiden neuen Tests erfolgt erst
im GitHub-Community-Lauf; kein lokaler Odoo-Test behauptet. Erwartete
reguläre CI-Zielzahl 256. Die getrennte Mindestbestands-Fehlerprobe bleibt
unverändert und wird nicht als Fachabnahme gezählt.

## Nächster Schritt

Die zwei in echtem Odoo reproduzierten Mindestbestandsfehler operativ beheben,
mit explizitem Lagerbezug, bereits zugesagten Zugängen und gemeinsamer
Transaktionssperre. Parallel laufende Bestellmengenarbeiten nicht überschreiben.
Neue GitHub- und Odoo.sh-Nachweise zu diesem Patch separat bestätigen.
