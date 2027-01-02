# 20.12.2026 – Projektretoure nur mit nachgewiesener ursprünglicher Aufteilung

Ausgang: `d4cecd58dcd9596e3f8a648ecddc790c4c4ad023`, Modul 19.0.5.178.218; Kandidat 19.0.5.178.219, ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand.

## Operativer Fehler und Korrektur

Die bisherige Retourenbrücke behandelte auch eine neue, als persistiert markierte Projektbestellposition mit fehlendem oder nicht nachgewiesenem ursprünglichem Wareneingangsanteil wie einen Altbestand: `min(Retourenmenge, aktuelle Projektreservierung)`. Das kann freie Lagerware fälschlich als Projektretoure behandeln und eine bestehende Projektreservierung freigeben. Der tatsächlich vorhandene Ledgerresolver kann den Nachweis bereits verbindlich verlangen, wurde hier aber ohne `require_known` aufgerufen.

Für neue nachverfolgte Positionen wird die belegte ursprüngliche Projekt-/Freilageraufteilung jetzt beim nativen Retourendialog, vor der tatsächlichen nativen Buchung und erneut in der Ledgerbrücke verlangt. Fehlende/mehrdeutige/nicht bestätigte Evidenz wird abgewiesen; belegte Null-Projektmenge bleibt eine gültige reine Lagerretoure. Die bisherige Reihenfolge (freier Anteil vor Projektanteil) und die unveränderte Legacy-Behandlung bei nicht nachverfolgten Bestellungen bleiben erhalten. Keine Nachbuchung, Migration, historische Datenänderung oder automatische Freigabe fremder Projektreservierungen.

## Tatsächliche Prüfungen

- Ausgang: [Schnelltests 50583075085](https://github.com/spreyer-prog/sab-p/actions/runs/50583075085) success, 1857 Python-Tests und 21 JS-Tests laut Logs; [Community 50583075050](https://github.com/spreyer-prog/sab-p/actions/runs/50583075050) success, 430 reguläre native Tests ohne Fehler, 8 PostgreSQL-Tests, 4 unabhängige ORM-Parallelfälle, 2 Mindestbestandsproben PASS. Die beiden separaten Aggregationsproben erreichten weiterhin KNOWN_FAIL 7 statt 3 und 2 statt 1. Community-Matrix-GUI inklusive persistierter Lieferantenzuordnung erfolgreich.
- Lokal: 13 isolierte Tests mit rekonstruierten tatsächlichen Methodenkörpern des Ausgangs und Kandidaten einschließlich tatsächlicher Ledgerresolver-Logik. Ausgang: 5 fehlgeschlagene Sollprüfungen (fehlende/unbekannte Evidenz in Bridge und Preflight, fehlendes Ursprungspicking); Kandidat 13/13 erfolgreich. Kompilierung der lokalen Methodenkörper erfolgreich. Kein vollständiger lokaler Checkout oder Odoo-Laufzeit.
- Bestehende isolierte Regressionen erweitert und Fixtures um Marker ergänzt. Native Retourenregression erweitert: synthetische, innerhalb eines Savepoints zurückgerollte Fehler-Injektion bei Wizard, button_validate und _action_done; Prüfung unveränderter Empfangsmenge, Reservierung, fehlender neuer Ereignisse und anschließender regulärer Retoure/Ersatzlieferung. Neue CI muss separat nachgewiesen werden.
- Chromium 144 mit Playwright gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, DNS für Git und Odoo.sh nicht verfügbar, GitHub-API verfügbar. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs, keine lokale Odoo-/PostgreSQL-Laufzeit.

## Grenzen

Dieses Paket behebt einen tatsächlichen operativen Retourenfehler, nicht die native Bestellaggregation. Diese bleibt zusammen mit revisionsübergreifender Nachtragsabrechnung und Enterprise-Abnahme offen. Keine Produktivdaten, kein Merge/Force-Push. Offener Odoo.sh-Merge-PR wurde nicht verändert.
