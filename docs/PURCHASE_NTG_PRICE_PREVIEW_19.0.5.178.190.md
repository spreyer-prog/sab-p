# NTG-Preisvorschau aus Einkaufszusatz – 19.0.5.178.190

18.12.2026; Ausgang `32db76c61495be6ee191cb86f951f45d4eb34e89`; nur `agent/leitfaden-gesamtstand`.

## Ausgangsnachweis

Schnelltests [50376017377](https://github.com/spreyer-prog/sab-p/actions/runs/50376017377)
und Community [50376017515](https://github.com/spreyer-prog/sab-p/actions/runs/50376017515)
completed/success. Gelesene Logs: 1648 Python, 21 JavaScript-Parserfälle, 420 native
Tests ohne Failures/Errors, 8 PostgreSQL-Tests, 4 reale ORM-Sitzungsszenarien,
beide Mindestbestandsproben PASS. Community-Browser: direkte Mengenänderung
UV1 6→7 und UV1/UV2 zurück auf 6; UV3 und Angebotsbasis unverändert.
Separat native Aggregation weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und
KNOWN_FAIL_2_INSTEAD_OF_1. Keine vollständige Abnahme.

## Operative Erweiterung

Die vorhandene Kandidatenliste für einen kundenabrechenbaren Einkaufsnachtrag
zeigt neben dem Katalog-EK den tatsächlichen Projekt-EK je Kalkulationseinheit,
die abgeleitete Kalkulationsmenge und den voraussichtlichen Netto-VK je Einheit
und gesamt. Die vorhandene Material- und Komponentenprüfung wird gemeinsam
für Vorschau und Auswahl verwendet. Die Vorschau verwendet ein ungespeichertes
Angebotszeilenobjekt mit der vorhandenen Preisberechnung einschließlich
Projektfaktoren, neuer NTG-Regel und Rundungsstand. Sie bindet keinen alten
Projektpreis, erzeugt keine Angebots-/Kunden-/Bestellposition und ist keine
kaufmännische Freigabe. Bei unklarer Zuordnung, ungültigen Werten oder fehlender
Berechtigung keine angenommene Nullpreisvorschau. Bestehende positive
EK-Voraussetzung bleibt unverändert. Tatsächlicher Preis nach Auswahl ist
maßgeblich; nach Änderungen Liste aktualisieren.

Lokal 4 isolierte Hilfsfunktionsprüfungen mit synthetischen Testdoppeln und
Python-Syntaxprüfung der lokalen Ausschnitte erfolgreich. Vorhandene native
Regression für 6 Materialeinheiten / Komponentenverhältnis 3 / EK 13
erweitert: Vorschau 39 EK je Kalkulationseinheit, Menge 2; Vergleich des VK
mit wirklich erzeugter NTG-Zeile, keine Änderung der Entwurfszeilen durch
die Vorschau, falscher Kontext ohne Preis. Neue CI und native Ausführung
noch nicht nachgewiesen. Kein lokaler vollständiger Checkout/Odoo/PostgreSQL.

## Grenzen

GitHub-API verfügbar; direkter Git-DNS fehlgeschlagen. Chromium 144 tatsächlich
gestartet, Navigation zu Odoo.sh ERR_BLOCKED_BY_ADMINISTRATOR; keine
authentifizierte Sitzung, Build-ID oder Enterprise-Logs. PR #1 unangetastet.
Keine historischen/produktiven Daten geändert; kein Merge/Force-Push.
Keine native Bestellaggregation und keine revisionsübergreifend verbindliche
Abrechnungsgrundlage umgesetzt; diese bleiben die zentralen offenen Pakete.
