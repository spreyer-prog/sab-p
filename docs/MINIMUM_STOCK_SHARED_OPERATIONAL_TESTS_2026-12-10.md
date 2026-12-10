# Gemeinsame Mindestbestandsauffüllung – operative Regressionen, 10.12.2026

Ausgangs-SHA `2c49eac021d03e95888c192134f48e311d367a2b`, Modulversion
`19.0.5.177.0`, ausschließlich `agent/leitfaden-gesamtstand`.
Kein Geschäftsmodell, keine Bestell- oder Lagerhistorie, keine Datenmigration
oder Modulversion geändert. Der native Historienadapter aus 177 bleibt erhalten.

## Tatsächlicher Codebefund

Der aktive Rechenweg in `sab_minimum_stock_fix.py` liest offene
`sab.purchase.requirement` und alte `sab.purchase.order.line`-Datensätze,
nicht die vollständigen nativen `purchase.order.line`- und
`stock.move`-Nachweise. `sab_minimum_stock.py` addiert den Zusatzbedarf
je ausdrücklich aktivierter Anforderung. Die native RFQ-Erstellung in
`sab_odoo_purchase_bridge_runtime.py` verwendet `quantity_to_order`.
Der gemeinsame Planer und der native Historienadapter sind noch nicht
operativ an diesen Weg angeschlossen. Zusätzlich fehlen im alten
Projektionsbereich vollständige Lager-/Firmenabgrenzung und ein gemeinsamer
Transaktionsschutz. Eine einfache Reduktion der zweiten Position wäre daher
keine sichere vollständige Korrektur.

## Testumfang

Zwei getrennte Projekte mit demselben Artikel, Bedarf 6 und 4 Stück,
physisch verfügbar 0, Mindestbestand 5. Die Testfixtures durchlaufen das
Angebot, die Schrankstückliste, die Technikfreigabe und die Einkaufsübergabe.
Alle Bestellungen sind echte native Entwürfe auf synthetischen Daten;
kein Lieferantenversand. Angebots-/Technik-Snapshots werden nach jeder
Bestellerzeugung gegen die vorherige Kopie geprüft.

| Fall | Verbindliches Soll |
| --- | --- |
| Keine Auffüllung | 6 + 4 = 10 |
| Einmal ausdrücklich gewählt | 11 + 4 = 15 |
| Manuell 3, zweite Position 0 | Nur 3; erneute identische Bestellung gesperrt |
| Beide Positionen gewählt | 6 + 4 + einmal 5 = 15 |
| Zwei aufeinanderfolgende RFQs mit Auffüllung | Insgesamt 15, nicht 20 |

Die ersten drei neuen Fälle gehören zur regulären Community-Auswahl.
Dazu werden drei bereits vorhandene native Auswahl-/Lieferantentests in
die verpflichtende Auswahl übernommen. Die beiden letzten Fälle
`TestSabSharedMinimumStockPending` bleiben strikt auf dem gewünschten
Sollwert, aber werden separat getaggt, damit der bekannte offene Fehler
nicht als grüne fachliche Prüfung oder als allgemeiner Installationsfehler
gezählt wird. Der separate CI-Probelauf nutzt ausschließlich dieselbe
wegwerfbare isolierte CI-Datenbank wie die normale Integration.

`check_minimum_stock_pending.py` verlangt beide echten Methodenstarts, genau
zwei Tests, keine Setup-Errors/Skips, konsistente Exitcodes und bei einem
bekannten Fehler die eindeutige Sollabweichung 20 statt 15. Jede andere
Fehlermeldung oder unvollständige Ausführung schlägt fehl. Ein Ergebnis
`KNOWN_FAIL_20_INSTEAD_OF_15` ist ausdrücklich kein bestandener Solltest.
Der unveränderte normale Logprüfer akzeptiert weiterhin ausschließlich null
Failures und Errors. Sobald beide Solltests nach der operativen Korrektur
grün sind, den separaten Probeweg entfernen und beide Fälle verpflichtend
in die normale CI-Auswahl übernehmen.

## Nachweis vor Veröffentlichung

- Ausgangs-GitHub-Schnelltests und Community erfolgreich, tatsächlich gelesene
  Logs: 489 isolierte Python-Tests, 248 echte Odoo-Tests, alle 248
  Zielmethoden gestartet, 0 Failures/Errors, fünf PostgreSQL-Paralleltests.
- Python-Syntax der drei neuen Dateien lokal erfolgreich.
- Sieben isolierte Tests des neuen Logklassifikators mit synthetischen Logs
  erfolgreich. Dies ist keine Odoo-Laufzeitprüfung. Die drei Git-Blobs stimmen
  mit den lokal geprüften Dateien überein.
- In diesem automatisierten Arbeitsstand kein nutzbarer authentifizierter
  Odoo.sh-Browser, direkter DNS-Zugriff fehlgeschlagen, keine lokale Odoo-
  oder PostgreSQL-Laufzeit gefunden. Neue echte Odoo-Tests werden erst im
  isolierten CI-Lauf ausgeführt und müssen anhand der neuen SHA geprüft werden.

Nächste operative Arbeit: gesicherte gemeinsame Auffüllmenge mit den bereits
entwickelten Bedarfs-, Reservierungs-, Historien- und Zugangsadaptern verbinden
und beide strikten Solltests sowie Paralleltransaktionen bestehen lassen.
Keine pauschale zweite technische Freigabe und keine historische Umschreibung.
