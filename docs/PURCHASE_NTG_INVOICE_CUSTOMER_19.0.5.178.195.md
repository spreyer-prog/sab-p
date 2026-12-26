# NTG-Abrechnung: vertraglicher Rechnungskunde (19.0.5.178.195)

Ausgang: `c7c1e60fcfd82c2e8b300d3978b3089a6829d6a6`, Modul 19.0.5.178.194, ausschließlich Entwicklungsbranch `agent/leitfaden-gesamtstand`.

## Ausgangsprüfung

Schnelltests [50434428376](https://github.com/spreyer-prog/sab-p/actions/runs/50434428376) und Community [50434428386](https://github.com/spreyer-prog/sab-p/actions/runs/50434428386) completed/success. Gelesene tatsächliche Logs: 1667 Python- und 21 JS-Tests, 420 native reguläre Tests ohne Fehler, 8 PostgreSQL-Tests, 2 Mindestbestandsproben. Beide getrennten Aggregationsdiagnosen enden weiterhin KNOWN_FAIL: 7 statt 3 sowie 2 statt 1. Der zweite Marker erscheint jetzt nach den zwei neu ergänzten Retouren-/Ersatzlieferungszyklen; deren Assertions wurden erreicht. Keine vollständige Abnahme.

## Operative Korrektur

Die vorherige NTG-Abrechnungsprüfung verglich Artikel, Firma, Währung und eindeutige Verkaufspositionslinks, aber nicht den Rechnungsempfänger. Daher konnte ein fremder, falsch verknüpfter Kundenbeleg rechnerisch die ursprüngliche Vertragsmenge/-summe beeinflussen. Die gemeinsame Prüfung verwendet jetzt den kommerziellen Partner der im Auftrag vereinbarten Rechnungsadresse und des tatsächlichen Belegs. Unterschiedliche Adressen desselben Kunden bleiben zulässig. Keine Annahme über Zahlungseingänge.

Bei fälligen Kundenrechnungen wird ein fremder Rechnungsempfänger (aktuell oder in berücksichtigter Historie) vor Buchung abgewiesen. Bei fälligen, mit einem SAB-P Auftrag mit NTG-Review verknüpften Gutschriften wird der Empfänger ebenfalls unter der vorhandenen Abrechnungssperre geprüft. Gutschriften sind nicht selbst Schlussrechnungen; echte Korrekturen bleiben zulässig. Die kommerzielle Übersicht schließt fremde Kundenbelege aus und erhöht die Zahl nicht eindeutig zuordenbarer Zeilen. Unverbundene Entwürfe bleiben unberücksichtigt. Keine Änderung existierender Rechnungen oder Vertragspositionen, keine ACL-Erweiterung, keine automatische Rechnungsstellung.

Lokale unabhängige Prüfung: 8 synthetische Tests des rekonstruierten Kundenzuordnungs-/Mengenrechenkerns und 5 der rekonstruierten Übersicht erfolgreich; kein vollständiger lokaler Odoo-Checkout oder native Laufzeit. Repository-Regressionen für falsche aktuelle und historische Belege, richtige alternative Adresse und nicht zuordenbare Historie ergänzt. Bestehende native Buchungsregression erweitert um fremden Rechnungsentwurf, fremde Gutschrift, korrekte Gutschrift an zweite Adresse und anschließende native Ersatzrechnung; Kandidaten-CI muss die tatsächliche ORM-Ausführung belegen. Keine historische oder produktive Buchung verändert.

## Grenzen

Chromium 144 tatsächlich gestartet, Navigation zum vorgegebenen Entwicklungsbranch ERR_BLOCKED_BY_ADMINISTRATOR. Direkter Git-/Odoo.sh-DNS fehlgeschlagen, GitHub-API verfügbar. Kein authentifizierter Odoo.sh-Zugang, aktuelle Build-ID, install.log/odoo.log oder lokale Odoo-/PostgreSQL-Laufzeit. PR #1 unangetastet, kein Merge/Force-Push.

Diese Korrektur ersetzt keine revisionsübergreifende Abrechnungsgrundlage und implementiert keine native Mehrfachaggregation. Die operative Aggregation benötigt weiterhin gemeinsamen Umbau von Bestellerzeugung, persistenten Materialmengen, Lagerbewegungen, Recovery und Kosten-/Projektanzeige. Kein Produktivfreigabenachweis.
