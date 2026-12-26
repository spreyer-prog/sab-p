# Gemeinsame Mindestbestandsauffüllung nach projektgebundenen Retouren (.211)

Datum: 19.12.2026. Nur Entwicklungsbranch agent/leitfaden-gesamtstand.
Ausgangscommit: bcd47c9162ca0d605e927814743d99df6bdb9515, Modulversion 19.0.5.178.210.
Kandidat: 19.0.5.178.211.

## Operativer Befund und Korrektur

Die bestehende gemeinsame Auffüllung weist jede projektgebundene Lieferantenretoure ab, auch wenn sie über den vorhandenen Wiederherstellungsdialog vollständig und korrekt ersetzt wurde. Der native Mengenadapter liefert bereits belegte Zugänge, Rückgaben und offene Ersatzbewegungen. Die bisherige operative Mengenprüfung und die SAB-P-Ledgerprüfung akzeptierten dagegen keine projektbezogene Retourenhistorie.

Die Bestellerzeugung nutzt jetzt unter der bestehenden Planungssperre ausschließlich exakt abgeglichene Projektretouren desselben Bedarfs und desselben direkten Lagerwegs. Nettozugänge werden aus den tatsächlichen Bewegungen ermittelt; nur wirklich offene Ersatzbewegungen zählen als zukünftige Versorgung. Der Ledgerabgleich verlangt den ursprünglichen, bereits gespeicherten Projektanteil jeder retournierten Eingangsbewegung, genau eine passende Entnahme pro Retoure, gegebenenfalls die zugehörige Reservierungsfreigabe und die korrekte Freigabemenge je Ereignis: freier Anteil zuerst, projektgebundener Anteil erst danach. Mehrfachretouren, Ersatzlieferungen sowie ausdrücklich freie Lagerartikel werden getrennt nachvollzogen. Abweichende Herkunft, Mengen, fehlende Ersatzbewegungen, Dubletten, falsche Freigabereihenfolge, unbekannte Aufteilung und sonstige Entnahmen/Freigaben werden weiterhin abgewiesen. Kein Buchungseingriff, keine nachträgliche Zuordnungsänderung, keine automatische Ersatzbewegung.

Synthetische native Sollfälle: A bestellt 11 (6 Projektbedarf + 5 Mindestbestand), B benötigt 4. A erhält 11, retourniert entweder 1 freien Artikel oder 6 (5 frei + 1 Projekt), stellt den fehlenden Wareneingang ausdrücklich wieder her und bucht die Ersatzlieferung. Danach muss B nur 4 nachbestellen. Ohne nachgewiesenen Ersatz bleibt die automatische Planung gesperrt. Kein Rechnungsbeleg wird erzeugt. Die Status- und Rollenregeln der existierenden Pfade bleiben bestehen.

## Nachweise / Grenzen

- Ausgangs-SHA: GitHub Schnelltests [50526507907](https://github.com/spreyer-prog/sab-p/actions/runs/50526507907) und Community [50526507883](https://github.com/spreyer-prog/sab-p/actions/runs/50526507883) abgeschlossen/success. Gelesene Logs: 1791 Python-Testfälle, 21 Node-Testfälle und zusätzliche isolierte Frontendchecks; 426 reguläre native Odoo-Tests, 2 separate Mindestbestandsproben ohne Fehler, vier unabhängige ORM-Parallelfälle. Beide neuen expliziten Lagerzugangsregressionen .210 wurden gestartet; die reguläre Suite schloss mit 0 Fehlern ab. Separate Aggregationsdiagnosen bleiben KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.
- Kandidat: 10 lokale isolierte Tests mit der exakten geänderten Journaldatei und Testdatei bestanden, beide Git-Blob-SHAs mit lokal geprüften Dateien abgeglichen. Zwei weitere lokale Tests des rekonstruierten tatsächlichen Mengen-Methodenkörpers bestanden. Syntaxprüfung der lokal geprüften Dateien erfolgreich. Zwei native End-to-End-Regressionen ergänzt; Kandidaten-CI und Odoo.sh/GUI noch nicht nachgewiesen.
- Chromium 144 mit Playwright gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder Enterprise-Logs; Git-DNS ebenfalls nicht verfügbar. GitHub-API verfügbar. Kein lokales Odoo/PostgreSQL.
- Keine historischen Belege oder Produktivdaten verändert; kein Merge, kein Force-Push. Projektbezogene Mehrfachallokation und revisionsübergreifende Nachtragsabrechnung weiterhin offen. Dieses Paket ist keine Umsetzung der Bestellaggregation und keine Gesamtfreigabe.
