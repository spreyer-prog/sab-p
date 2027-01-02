# Objektnachlass und Abgleich mit der Vertragsbasis – 27.12.2026

Ausgang: `32ae3158b6ae21d49dff45a9a069157eaac72415`, Modul .412, ausschließlich `agent/leitfaden-gesamtstand`.

## Befund am Ausgangscode

`sab_offer_calculation_group.py` berechnet die ausgewiesene Netto-Angebotssumme als Positionssumme abzüglich Objektnachlass zuzüglich Fracht. `sab_offer_calculation_runtime.py` übernahm dagegen die kalkulierten Einzelpreise in die nativen Auftragspositionen ohne diesen Objektnachlass und ohne eine separate Frachtposition. Der direkte Lieferschein-Rechnungsweg und die Nachtrags-Schlussrechnung verwenden diese nativen Vertragspositionen. Beispiel: 1.000 EUR, 10 % Objektnachlass, 40 EUR Fracht ergeben 940 EUR Angebotsnetto, nicht 1.000 EUR. Die bisherige .412-CI belegt die vier konkreten Rechnungsabläufe ohne Nachweis dieser Kombination.

## Korrektur und Grenze

- Neue oder ausdrücklich synchronisierte normale SAB-P-Angebotsentwürfe übernehmen den Objektnachlass in die nativen Positionsrabatte, auch beim Ändern des Kopfrabatts. Technische Nachtragsprüfentwürfe übernehmen den ursprünglichen Kopfrabatt nicht zusätzlich. Bestehende freigegebene Angebote und ihre Positionen bleiben unverändert.
- Abgleich der nativen Vertragspositionen ohne Abschlagszeilen mit der festgeschriebenen Netto-Angebotssumme vor Standardrechnung, Abschlagsassistent, direkter Lieferscheinrechnung, Nachtrags-Schlussrechnung und beim Buchen neuer Ausgangsrechnungen. Fehlender Positionsrabatt, nicht endliche Werte oder Währungsrundungsabweichung sperren; keine automatische Änderung historischer Belege. Gutschriften und bereits gebuchte Belegaufrufe werden nicht verändert.
- Fracht ist noch nicht eindeutig auf einzelne Lieferungen verteilt. Die automatische Rechnung zum einzelnen Lieferschein wird bei Fracht ausdrücklich gesperrt. Auch eine normale Rechnungsaktion wird bei unvollständiger nativer Vertragsbasis gesperrt. Kein erfundener Frachtverteilungsschlüssel, keine automatische nachträgliche Änderung einer Vertragszeile. Vollständige Frachtabbildung und Rundungsausgleich sind noch offene fachliche Funktionen.

## Prüfnachweis

Ausgang .412: GitHub Schnelltests [52114501623](https://github.com/spreyer-prog/sab-p/actions/runs/52114501623), Community [52114501681](https://github.com/spreyer-prog/sab-p/actions/runs/52114501681) beide success. Gelesener Job 161145307020: 599 native Tests, 0 failed / 0 errors; vier benannte Angebot-bis-XRechnung-Methoden gestartet; drei Aggregations-Sollproben, Community-Matrix-GUI PASS. Kein aktueller Odoo.sh-Nachweis.

Lokal 10 synthetische Prüfungen der neuen Abgleichsfunktion und fünf Prüfungen des Rabattsynchronisationsfragments bestanden, Syntax dieser Fragmente geprüft. Neue native Regressionen im bestehenden TestMaterialControl: Objektnachlass bis zum gebuchten Lieferschein und XRechnung; nicht abgebildete Fracht sperrt Lieferscheinrechnung und normalen Rechnungsassistenten. Native Kandidaten-CI und Odoo.sh-Abnahme stehen aus. Keine lokale Odoo-Runtime oder vollständiger Checkout (DNS); SHA-basierter Kandidat per GitHub-API. Keine Produktivdaten, keine historischen Änderungen, kein main, kein Merge.


## CI-Nachtrag 27.12.2026
Ausgang `1c830eb1a605a3f492f2a1cae6765fc6f918d09a`: Schnelltests [52119521247](https://github.com/spreyer-prog/sab-p/actions/runs/52119521247) failure; Job 161160886062 meldet vier Fehler im isolierten AtomicPostingTest (fehlende neue Methode im Recordset-Testdouble), 2130 Tests ausgeführt. Community [52119521282](https://github.com/spreyer-prog/sab-p/actions/runs/52119521282) success; Job 161160886998: 601 reguläre native Tests ohne Fehler, alle drei Aggregationsproben PASS, Matrix-GUI inklusive Lieferantendialog und technischer Freigabe PASS. Korrektur ausschließlich Testdouble; die neue Abrechnungssperre im Produktcode bleibt unverändert. Neue gezielte Regression: fehlgeschlagener Kopfabgleich verhindert native Buchung und rollt den Sperrbereich bei gemischter Rechnung/Gutschrift zurück; Reihenfolge und Rechnungsumfang geprüft. Sechs lokale isolierte Tests mit dem übernommenen tatsächlichen _post-Methodenrumpf bestanden (Testdatei FNV-1a 21ddd2d8). Keine neue Modulversion, keine Produktivdaten. Kandidaten-CI separat nachweisen. Kein lokaler vollständiger Checkout/Odoo-Runtime, DNS für GitHub und Odoo.sh im Container fehlgeschlagen; GitHub-API verfügbar, keine authentifizierte Odoo.sh-Sitzung oder Buildlogs in diesem Lauf. Frachtzuordnung und vollständige Enterprise-GUI-Abnahme bleiben offen.
