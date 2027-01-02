# Wareneingang: einheitliches exaktes Mengenraster – 19.0.5.178.111

15.12.2026. Ausgang `d99efab11c6e5fbb3fec818c14b463f7bde03959`. Nur Entwicklungsbranch agent/leitfaden-gesamtstand.

## Befund und Korrektur (Benutzerpunkte 4 und 11)

Der vorhandene direkte Wareneingangsdialog verglich den offenen Rest als Decimal aus einer binären Float-Repräsentation mit der Eingabe. Beispiel: offen 0,1 + 0,2 = 0.30000000000000004, eingegeben 0,3: fälschlich Teilbuchung; umgekehrt wurde die gültige Eingabe als nicht darstellbar oder als Überlieferung behandelt. Die native Bewegungsverteilung hatte bereits eine separate Toleranz. Reproduktion lokal an den gelesenen Funktionskörpern, nicht am historischen P00130.

Ein gemeinsames Mengenraster normalisiert jetzt Rest- und Liefermenge sowie die Kapazitäten direkter Lagerbewegungen. Toleranz ist zusätzlich auf einen sehr kleinen Bruchteil der jeweiligen Mengeneinheit begrenzt; echte Bruchteile einer Schrittweite, negative/nicht endliche Mengen und positive Werte, die zu null würden, bleiben ungültig. Auch negative/ungültige Restmengen und doppelte Identitäten zwischen offenen und abgeschlossenen Positionen werden abgewiesen. Voll-/Teilbuchung und die rote Übermengenanzeige verwenden dieselbe Logik. Echte Mehrmengen erfordern weiterhin ausdrückliche Bestätigung; geschlossene Positionen bleiben gesperrt. Keine Änderung der Lagerbuchungswege, historischen Belege oder EK-Referenzen.

## Nachweise

Ausgang: Schnelltests [49485932645](https://github.com/spreyer-prog/sab-p/actions/runs/49485932645) success (Log: 1234 Python-Tests, 6 übersprungen; JavaScript success). Community [49485932549](https://github.com/spreyer-prog/sab-p/actions/runs/49485932549) success; gelesener Log: 370 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS. Die separate native Aggregationsdiagnose meldet weiterhin KNOWN_FAIL_7_INSTEAD_OF_3; keine fachliche Abnahme.

Lokale isolierte Kandidatenprüfung: 13/13 erfolgreich; dieselbe Fallgruppe mit bisheriger Eintritts-/Anzeige-Logik 6 Failures, 2 Errors. Python-Syntax der Kandidaten-Funktionskörper und Tests geprüft. Die bestehende Verteilungslogik wurde in die neue gemeinsame Rasterprüfung eingebunden. Zwei vorhandene AST-Testadapter laden den gemeinsamen Helfer; neue native Meterrollen-Regression: 19,7 m Teilzugang von 20 m, Eingabe 0,1 + 0,2 m für die Restbuchung, keine Überlieferung, kein Rechnungsentwurf, unveränderte Bestellmenge, korrekte Projektreservierung und unveränderte Kostenbasis. Kandidaten-CI und Odoo.sh/GUI noch offen; kein lokales Odoo.

Direkte DNS-Auflösung github.com/www.odoo.sh fehlgeschlagen; GitHub-API verfügbar. Chromium gestartet, Navigation im Zeitlimit ohne Seite. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log verfügbar; Ausgangs-Commitstatusliste leer. Isolierter SHA-basierter Kandidat, bestehender PR nicht verändert, kein Merge/Force-Push/Produktivzugriff.

## Restaufgaben

Keine Implementierung der projektübergreifenden Bestellaggregation in diesem Paket. Die Mehrfachzuordnung muss gemeinsam die native Bestellpositionsanlage, die inverse Bedarfsrelation, die per Bedarf getrennten Stock-Move-Herkünfte und die bedarfsbezogenen Mengen-/Rechnungsresolver umstellen. Bestehende 7→3-End-to-End-Probe einschließlich Retoure und Ersatzbewegung bleibt verbindlich. Kundenlieferschein, revisionsübergreifende Nachtragsabrechnung und vollständige GUI-/Rollenabnahme ebenfalls offen.
