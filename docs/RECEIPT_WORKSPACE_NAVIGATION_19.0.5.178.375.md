# Wareneingang: rollenabhängiger Einstieg und klare Buchungsbeschriftung – 19.0.5.178.375

Ausgang: `2a096fe08768512baa9ee49019f803434cb38d0c` (.374), ausschließlich `agent/leitfaden-gesamtstand`.

## Operative Korrektur

Quellbefund: Die Wareneingangsliste rief unmittelbar die strenge Buchungsaktion auf. Bei offenen Lieferanteneingängen ohne Versandnachweis oder für reine Einkäufer konnte deshalb schon das Öffnen des Vorgangs an der Buchungsprüfung scheitern, obwohl Leserechte bestanden. Die neue Listenaktion trennt Einsicht und Buchung. Leseberechtigte sehen den konkreten Eingang mit Artikelübersicht oder Einzelbewegungen; bei fehlender Lagerrolle, Schreibberechtigung, aktiver Firma oder Versandbestätigung liefert die Navigation einen nicht editierbaren Aktionskontext und blendet die SAB-P-Buchungsbuttons aus. Der ausdrückliche Buchungsaufruf und die native Buchungssperre bleiben unverändert und prüfen weiterhin verbindlich Rolle, Versand, Firma und Daten. Keine ACL-Änderung, kein sudo, keine neue Buchungslogik, keine Änderung bestehender Belege. Normale Lagerwege, Retouren und abgeschlossene Belege bleiben auf ihrem bisherigen Pfad.

Der Vollbuchungsbutton heißt „Kompletten Wareneingang buchen“, Teilbuchung bleibt „Teilwareneingang buchen“. Der Buchungsdialog bezeichnet kumulierte erhaltene und offene Mengen eindeutig. Die bereits vorhandene Artikelgruppierung, Aufteilung und Restlieferung bleiben unverändert.

## Nachweis und Grenzen

Vier lokal ausgeführte isolierte Tests der tatsächlichen Kandidatenmethoden bestanden (FNV-1a der extrahierten Python-Quelle dca6e984, Testdatei 985657c0). Die bestehende native Rollenregression ist erweitert: Einsicht bei fehlendem Versand und Einkauf ohne Lagerrolle, ausdrückliche Buchung weiterhin abgewiesen; der bestehende aggregierte Teil-/Restzugang öffnet über den neuen Listeneinstieg. Native Kandidaten-CI und effektive Enterprise-Ansicht müssen noch bestätigt werden.

Ausgangs-CI: Schnelltests 51969177599 success, Community 51969177590 beim Abruf in progress. GitHub-API verfügbar; direkter Checkout und Odoo.sh-DNS fehlen; Chromium tatsächlich gestartet, ohne erreichbare authentifizierte Seite. Keine lokale Odoo-Runtime. Hauptdokumente abgerufen, relevante Abschnitte ausgewertet; historische Detailreferenzen nicht vollständig einzeln nachgelesen. Keine parallelen Subagenten verfügbar. Keine Produktivdaten, kein main, kein Merge.

Nächster Schwerpunkt: tatsächliche Fertigprodukteinlagerung samt nativer Bewertung und eindeutiger Produktionsidentität, ohne Inventurkorrektur oder ungeprüfte Buchungsabkürzung; aktuelle Odoo.sh-GUI und verbleibende End-to-End-Abnahme.
