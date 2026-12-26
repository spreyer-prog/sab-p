# SAB-P 19.0.5.178.77 – unabhängiger Abgleich direkter Liefermengen

Ausgang 178.76 (`9eadb653c229a0b03e101a3fbaf4ff1969a70a2e`): GitHub-Schnelltests 49143155984 und Community 49143155976 success; 994/997 isolierte Python-Prüfungen (3 übersprungen), 347 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Die operative direkte Liefermengenerfassung prüft bei identischer Bestell- und Lagereinheit jetzt ebenfalls die tatsächlich abgeschlossenen zählenden Lagerbewegungen statt die gerundete Empfangsanzeige mit sich selbst abzugleichen. Falsche Artikel und nicht endliche/negative Bewegungsmengen werden abgewiesen. Neun lokale isolierte Methodenkörperprüfungen erfolgreich (Ausgang: neun fehlgeschlagene Assertions/Subtests). Native Regression mit echter Teil-/Restbuchung und Fehler-Injektion in den lesenden Bewegungsresolver erweitert; Kandidaten-CI, Odoo.sh und GUI offen. Keine historische oder produktive Datenänderung; keine operative Bestellaggregation.

## Ausgangsfehler und Änderung

`_entry_stock_quantities` nutzt `_native_line_quantities_in_uom(..., round_quantity=False)`.
Bei identischer Bestell- und Produktmengeneinheit hat der bisherige Helfer
`qty_received` direkt zurückgegeben. Die nachgelagerte Prüfung verglich deshalb
die Empfangsanzeige mit derselben Anzeige. Die bereits für abweichende Einheiten
vorhandene Auswertung abgeschlossener Bewegungen wird nun auch im exakten
Abgleich gleicher Einheiten verwendet. Der bestehende kaufmännische
Anzeigezweig mit round_quantity=True und gleicher Einheit bleibt unverändert.
Nur nach Odoo-Empfangssemantik zählende Bewegungen werden berücksichtigt,
einschließlich der nativen Retourenregeln; ungebuchte und stornierte Bewegungen
bleiben ausgeschlossen. Der Dialog prüft danach wie bisher die Darstellbarkeit
in Lagereinheit und Übereinstimmung mit der nativen Empfangsanzeige. Die
Buchungsmaske lehnt eine widersprüchliche Historie ab, statt eine falsche
Restmenge zur erneuten Buchung vorzuschlagen.

## Prüfungen

Lokal aus dem gelesenen Funktionsausschnitt rekonstruierter Ausgangs- und
Kandidatenmethodenkörper: 9 Testmethoden, Ausgang 9 fehlgeschlagene
Assertions/Subtests, Kandidat 9/9. Fälle: fehlende oder abweichende Historie,
fremder Artikel, alternative Bewegungseinheit, Retoure, ungebuchte Bewegung,
negative/NaN/unendliche Menge, gültige Historie und unveränderte kaufmännische
Anzeige. Python-Syntax des lokalen Kandidatenausschnitts und Testskripts
erfolgreich. Das ist keine Ausführung der vollständigen Repository-Testdatei.
Diese wurde zusätzlich erweitert. Die echte native Teil-/Restlieferungsregression
prüft nach einer tatsächlichen Teilbuchung die Ablehnung eines ausschließlich
im lesenden Resolver simulierten Fehlbefunds und bucht danach die echte Restmenge
weiter. Keine künstliche Änderung abgeschlossener Bewegungen.

## Arbeitsumgebung und Grenzen

GitHub-API verfügbar; direkter Git-Checkout und HTTP-Zugang wegen DNS nicht
verfügbar. Chromium/Playwright gestartet, Odoo.sh-Navigation
ERR_BLOCKED_BY_ADMINISTRATOR; keine authentifizierte Sitzung, Build-ID oder
Installations-/Serverprotokolle gelesen. Kein lokales Odoo oder PostgreSQL.
GitHub-Commitstatus auf Ausgangs-SHA leer. Bestehenden PR #1 nicht verändert.
Isolierter SHA-basierter Arbeitsstand, Veröffentlichung ausschließlich auf
agent/leitfaden-gesamtstand mit erwarteter HEAD-Prüfung, ohne Force-Push.
Keine neue Automation, keine historischen Datenkorrekturen, keine Rechnungen.

Der Kandidat braucht seine eigene native CI und Odoo.sh-/Rollen-/GUI-Abnahme.
Die separate 7→3-Aggregationsdiagnose ist weiterhin nicht bestanden. Die
Bestellaggregation braucht operative Mehrfachallokation einschließlich
Mengenfortschritt, Lagerbewegungen und Rücksendungen; sie wurde hier nicht
aktiviert.
