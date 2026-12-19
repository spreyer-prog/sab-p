# Mindestbestand: isolierte gemeinsame Auffüllplanung – 19.0.5.158.0

## Ausgangslage am 09.12.2026

Ausgangscommit `95697df7acce12838d62bd46727202bf7c2b1110`, nur `agent/leitfaden-gesamtstand`.
Beide GitHub-Workflows der Ausgangsbasis erfolgreich: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48269460225) und [Odoo Community](https://github.com/spreyer-prog/sab-p/actions/runs/48269460231). Kein Odoo.sh-Commitstatus in GitHub; der vorherige direkte Odoo.sh-Nachweis meldete 513 Tests ohne Fehler, aber Buildstatus Warning. In diesem Lauf kein authentifizierter Odoo.sh-Browser und keine lokale Odoo-/PostgreSQL-Testinstanz verfügbar.

Paket B aus PARALLELE_ENTWICKLUNG_2026-12-07.md: Die aktuelle Projektion in sab_minimum_stock_fix.py summiert nur alte SAB-Bestellzeilen und trennt weder Firmen noch Lager. _sab_policy_order_quantity in sab_minimum_stock.py addiert denselben Auffüllwert je markiertem Bedarf. Eine gemeinsame, exakt rechnende Planung ist deshalb Voraussetzung vor Eingriffen in Bestellmengen.

## Neue Rechenfunktion

sab_minimum_stock_plan.py ist ein isoliertes, noch nicht in Odoo importiertes Python-Modul. Es erhält vollständige, normalisierte Datensätze für Firma, Lager, native Produktvariante und Referenzmengeneinheit. Pro Bereich gibt es genau einen Bestandssnapshot, eine Summe der noch physisch fehlenden Pflichtbedarfe und eine Summe der qualifizierten offenen Zugänge. Bereits reservierter Bestand wird nicht nochmals als Fehlbestand abgezogen:

- Voraussichtlich frei = bereits frei + max(offene Zugänge minus physischer Fehlbedarf, 0).
- Zusatzbedarf = max(Mindestbestand minus voraussichtlich frei, 0).
- Ein gemeinsamer Zusatzbedarf hat höchstens einen ausdrücklich ausgewählten automatischen Auffüllbedarf als Zuordnung. Ohne Auswahl keine Zuordnung und keine Bestellung.
- Bei mehreren berechtigten gewählten Bedarfen verwendet der isolierte Plan deterministisch die kleinste persistente Bedarfs-ID. Diese technische Entscheidung ist noch keine verbindliche Benutzer-/Kostenstellenzuordnung.
- Identische Bedarfs-/Zugangsidentitäten, widersprüchliche Einheiten, unbekannte Bereiche und ungültige Mengen führen zu einer Ausnahme. Fraction verhindert Rundungsfehler der reinen Arithmetik.

Beispiel: zwei physische Fehlbedarfe von je 6 Stück, frei 0, keine offenen Zugänge, Mindestbestand 5. Der Plan liefert einmal 5 Stück Zusatzbedarf, also insgesamt 17 statt 22 Stück. Bei 17 offenen Zugängen und 12 physisch fehlenden Stück beträgt der Zusatzbedarf 0. Ein Zugang eines anderen Lagers oder einer anderen Firma wirkt nicht auf diesen Bereich.

## Noch nicht aktiviert / nächstes Paket

Die Rechenfunktion verändert keine vorgeschlagenen oder tatsächlichen Bestellmengen, Reservierungen, Freigaben, historischen Preise oder Lagerbuchungen. Die aktuellen Betriebsfehler werden erst durch einen gesicherten Adapter und dessen Anbindung behoben. Insbesondere:

1. Firmen-/Lagerzuordnung muss aus dem tatsächlichen Bestell-/Lagerweg stammen, nicht aus globalen Suchdomänen oder pauschal env.company. Die bisherige Bestandsfunktion arbeitet teilweise über produktbezogene SAB-Bewegungen ohne Lagerabgrenzung. Fehlende Zuordnungen dürfen nicht stillschweigend einem Lager zugeschlagen werden.
2. Physische Fehlbedarfe über alle aktiven Pflichtanforderungen im gleichen Bereich erfassen. Optionale/stornierte Anforderungen ausschließen, Retouren und Teilwareneingänge über tatsächliche Bewegungen berücksichtigen.
3. Native und historische Bestellungen nach Status, Ziel, tatsächlich offenem Zugang und Mengeneinheit auflösen; bereits erhaltene Mengen nicht nochmals zählen. Native/Legacy-Spiegel müssen vom Adapter kanonisch dedupliziert werden. Zwei verschiedene Modell-IDs können sonst dieselbe Lieferung bezeichnen. Die reine Funktion kann das nicht feststellen.
4. Mengenwahl, Ausschluss mit 0, manuell gesetzte Bestellmengen und ausdrückliche Auffüllung getrennt behandeln. Kein automatischer Wechsel zu einer nicht ausgewählten Position. Bestehende Bestellungen bleiben unverändert.
5. Vor Bestellerzeugung unter gemeinsamer Bereichssperre neu berechnen; auch parallele Bestellungen und normale Odoo-Zugangswege prüfen. Reine Berechnung ohne Sperre verhindert keine Überbestellung zwischen zwei Transaktionen.
6. Erst mit echten Odoo-Regressionen in der Entwicklungsdatenbank den alten Berechnungspfad ersetzen; mindestens zwei Bedarfe, zwei Firmen/Lager, offene native Bestellung, Teilwareneingang/Rückgabe, manuelle Menge und zwei gleichzeitig bestellende Benutzer prüfen. Beide Bestelleinstiege und Lieferantendialog müssen konsistent bleiben.

## Prüfung

Lokale Python-Syntaxprüfung beider neuen Dateien erfolgreich; 12 isolierte unittest-Methoden einschließlich der vorgenannten Rechenfälle, exakter Bruchteile und negativer Eingaben bestanden. Git-Blob-SHAs des geprüften Codes: Modell 860d6ec6e9fb931e0768d175c9922f1a6e6d2dfe, Tests d5834df73410fac854b76dbaf43052dffb32b71c. Der bestehende Schnelltest-Discovery-Pfad erfasst die neue Testdatei automatisch. Keine ORM-/Upgrade-/Paralleltransaktionsprüfung in diesem Paket. Neue GitHub-CI und Odoo.sh getrennt nachweisen.
