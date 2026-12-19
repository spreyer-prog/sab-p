# Nachtragsabrechnung: Vertragsobergrenze nach Klärung – 19.0.5.178.194

19.12.2026, ausschließlich `agent/leitfaden-gesamtstand`.
Ausgangs-HEAD `0e7721210cbabc778f6722e08488519fed556bda`, Modul 19.0.5.178.193.

## Ausgangsnachweis

Schnelltests [50413546780](https://github.com/spreyer-prog/sab-p/actions/runs/50413546780)
und Community [50413546802](https://github.com/spreyer-prog/sab-p/actions/runs/50413546802)
completed/success. Tatsächlich gelesene Jobs: 1.658 isolierte Python-Prüfungen,
420 native Odoo-Tests ohne Fehler, 8 PostgreSQL-Paralleltests, vier konkurrierende
ORM-Szenarien, beide Mindestbestandsproben PASS, Materialmatrix-GUI einschließlich
Lieferantenzuordnung, Austausch, Entfernung und direkter Mengenänderung PASS.
Separate Aggregationsproben weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und
KNOWN_FAIL_2_INSTEAD_OF_1. Commitstatus-Liste leer. Offener PR #1 unberührt.

## Operative Korrektur

Der native Rechnungsposting-Einstieg prüfte bisher Menge, Netto-Obergrenze,
eindeutige Vertragspositionsverknüpfung und Mengeneinheit nur, solange eine
technische Nachtragsprüfung offen war. Nach Storno einer leeren Prüfung oder
dokumentierter Nichtabrechnung wurde der gesamte Prüfaufruf übersprungen.
Die Freigabe zur Schlussrechnung wird jetzt von der bestehenden kumulativen
Vertragsmengen-/Nettoprüfung getrennt. Bei Aufträgen mit technischen
Einkaufsnachtragsrevisionen bleibt diese Prüfung wirksam, auch nach Klärung.
Die eigentliche Schlussrechnungssperre gilt weiterhin nur bei offenen
Nachträgen. Normale Aufträge ohne solche Revisionen bleiben unverändert.
Gebuchte, eindeutig verknüpfte Gutschriften bleiben anrechenbar; keine
Änderung historischer Rechnungen, Vertragswerte, Daten oder Mengeneinheiten.

Synthetisches Beispiel: beauftragt 10 Stück zu 100 EUR netto, bereits 4 Stück
zu 100 EUR gebucht. Nach Klärung sind 7 zusätzliche Stück ebenso unzulässig
wie 6 Stück zu 101 EUR. Die korrekte Schlussrechnung über 6 Stück zu 100 EUR
bleibt möglich. Die vorhandene native Regression prüft beide tatsächlichen
Posting-Einstiege mit Savepoint, Entwurfszustand und unveränderter erster
Rechnung. Keine zusätzliche Rechnung aus Wareneingang.

## Prüfgrenze

Neun lokale isolierte Prüfungen der rekonstruierten Methoden und
Testdoppel erfolgreich, dieselben Tests am bisherigen Aufruf: drei
erwartete Fehler (fehlende Mengen-/Netto-Sperre nach Storno bzw. Nichtabrechnung).
Python-Syntax des lokalen Kandidatenausschnitts bestanden. Neun entsprechende
isolierte Tests in der bestehenden Quellcode-Testdatei ergänzt; native
Regression erweitert. Kein vollständiger lokaler Checkout oder Odoo-/PostgreSQL-
Laufzeit; Kandidaten-CI und Enterprise separat nachweisen.
GitHub-API verfügbar; direkter Git-/Odoo.sh-DNS fehlgeschlagen,
Chromium 144 tatsächlich gesteuert, Navigation ERR_BLOCKED_BY_ADMINISTRATOR.
Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder gelesene Enterprise-Logs.

Diese Korrektur ist keine Freigabe der Nachtragsabrechnung: dokumentierte
Kundenbeauftragungen sind noch nicht als native zusätzliche Vertragsgrundlage
abrechenbar. Bei widersprüchlichen Alt-Rechnungslinks erfolgt eine Sperre
statt stiller Verrechnung; Klärung über Standardkorrekturprozesse.
Keine operative Mehrfachallokation oder Änderung bestätigter Bestellungen.
Die 7→3- und 2→1-Umsetzung sowie die revisionsübergreifende Abrechnungsbasis
bleiben die zentralen offenen Pakete. Keine Änderung an main, kein Merge,
kein Force-Push, keine Produktivdaten.
