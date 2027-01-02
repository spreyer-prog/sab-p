# Lieferantenartikelnummer aus dem tatsächlichen Bestelltext – 19.12.2026

Ausgang: `bc3039292a0b4bd6668c401de44c8ba99f55822b`, Modul 19.0.5.178.213. Ausschließlich Entwicklungsbranch `agent/leitfaden-gesamtstand`.

## Reproduzierter Fehler und operative Änderung (Benutzerpunkte 2 und 13)

Die bisherige sichtbare Spalte in nativen Bestellungen bezog die Lieferantenartikelnummer aus dem veränderbaren Stammdatensatz des Projektbedarfs; bei expliziten Lagerartikeln fehlte diese Projektzuordnung. Der sichtbare Wert konnte daher vom tatsächlich erzeugten Bestelltext abweichen. Außerdem ließ der Beschaffungspfad mehrzeilige Lieferantenartikelnummern zu, die zwei gleich bezeichnete Referenzzeilen im Bestelltext erzeugen konnten. Die vorhandene Freigabeprüfung sperrte solche Entwürfe erst später.

- Neue nicht gespeicherte, schreibgeschützte Spalte „Lieferanten-Art.-Nr. (Bestelltext)“ direkt in den nativen SAB-P-Bestellpositionen. Für Projekt- und freie Lagerartikel wird ausschließlich die eindeutige, nicht leere Referenz im tatsächlichen nativen Bestelltext angezeigt. Fehlende, mehrdeutige oder nicht klassifizierte Zuordnungen ergeben keinen scheinbar gültigen Wert. Alte Stammdatenspalte optional einblendbar.
- Vor der nativen Projektbestellerzeugung dieselbe Einzeiligkeitsprüfung für die gewählte Nummer; bei fehlerhafter Nummer oder bereits enthaltener Referenz im Produkttext verständlicher Abbruch. Führende Nullen bleiben erhalten, äußere Leerzeichen werden bereinigt. Keine willkürliche Auswahl einer Nummer; vorhandene Freigabe-/Versandprüfung unverändert.
- Keine Änderung vorhandener Bestelltexte, freigegebener Bestellungen, Mengen, Lager-/Rechnungsbuchungen, Angebots-/Technikreferenzen oder Produktivdaten. Keine neue Migration; die neue Anzeige ist nicht gespeichert. Keine tatsächliche native Mehrfachaggregation.

## Nachweise / Abnahmegrenzen

Ausgangs-SHA: GitHub Schnelltests [50543846030](https://github.com/spreyer-prog/sab-p/actions/runs/50543846030) und Community [50543846128](https://github.com/spreyer-prog/sab-p/actions/runs/50543846128) abgeschlossen/success. Gelesene Joblogs: 1817 Python-Tests, 21 JS-Tests, 430 native Odoo-Tests (0 Failures/Errors), 8 PostgreSQL-Tests, beide Mindestbestandsproben PASS. Beide separaten Aggregationsproben weiterhin KNOWN_FAIL (7 statt 3 und 2 statt 1). Das ist kein Aggregationsnachweis.

Lokal 7 isolierte Prüfungen der Kandidaten-Helfer und des Beschreibungsmethodenkörpers mit synthetischen Testdoppeln erfolgreich, Syntax dieser Fragmente geprüft. Drei Ausgangscode-Beispiele erzeugten nachweislich unbereinigte bzw. doppelte Referenzen. Bestehende isolierte Testdatei um 7 Methoden erweitert; bestehende native Regressionen für fehlerhafte Quellnummer, Eindeutigkeit, Stammdatenabweichung und freie Lagerposition ergänzt. Neue vollständige CI und native/GUI-Abnahme noch nicht nachgewiesen. Keine lokale Odoo-/PostgreSQL-Laufzeit. GitHub-API funktionsfähig, direkter Git-Checkout DNS-Fehler, Chromium 144 tatsächlich gesteuert; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, kein authentifizierter Browser/Build-ID/Enterprise-Protokoll. Kein Produktivzugriff.

## Nächster Schritt

Native Kandidaten-CI und Ansicht getrennt prüfen. Projektbezogene Mehrfachallokation, deren native Bestellerzeugung, Bedarfs-/Lager-/Retouren-/Kostenintegration sowie revisionsübergreifende Nachtragsabrechnung bleiben offen. Dieses Paket ersetzt diese Arbeit nicht.
