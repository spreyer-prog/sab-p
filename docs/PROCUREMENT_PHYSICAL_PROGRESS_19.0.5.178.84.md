# SAB-P 19.0.5.178.84 – Physische Materialvollständigkeit bei fehlendem EK

Ausgang: 19.0.5.178.83, `b34f7c3e07313f95beb42c45066f44ce440c781e`. Nur Entwicklungsbranch agent/leitfaden-gesamtstand.

## Fehler und Korrektur

Projektübersicht, Beschaffungspaket und ältere Stücklisten berechneten den Materialfortschritt ausschließlich EK-gewichtet, solange mindestens ein EK positiv war. Ein fehlender Artikel ohne EK konnte damit unsichtbar werden: 150 EUR vollständig verfügbar + ein fehlender Artikel mit 0 EUR ergaben 100 % und im Projekt den Status vollständig. Auch ein sehr gering bewerteter fehlender Artikel konnte wegen der 99,999-%-Grenze fälschlich Vollständigkeit auslösen.

Alle operativen Fortschrittsberechnungen nutzen dieselbe Regel: bei ausschließlich positiven Preisen bleibt die bisherige EK-Gewichtung; sobald eine relevante Position keinen positiven EK hat, wird der Mittelwert der positionsweisen Erfüllungsgrade verwendet. Damit werden Stück, Meter und kg nicht addiert. Nullmengen zählen nicht; optionale/stornierte Anforderungen bleiben ausgeschlossen. 100 % nur bei vollständiger Deckung jeder einbezogenen Position; ein unvollständiges Ergebnis bleibt bei zweistelliger Anzeige unter 100 %. Geldbeträge, Materialbedarf, Freigaben, Preise, Lagerbuchungen und Angebots-/Technikreferenzen werden nicht geändert. Ein tatsächlicher Null-EK und ein fehlender EK sind hinsichtlich der physischen Vollständigkeit gleich zu behandeln.

## Nachweise und Grenzen

Ausgangs-CI: Schnelltests 49188170722 und Community 49188170766 abgeschlossen/success. Gelesene Logs: 1046 isolierte Python-Tests, 3 übersprungen; 351 native Tests ohne Fehler, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Zwölf lokale isolierte Tests erfolgreich: neun Rechentests und drei Tests des rekonstruierten tatsächlichen Projekt-Methodenkörpers. Zwei Assertions schlagen auf dem bisherigen Methodenkörper fehl. Syntax der lokal rekonstruierten Dateien geprüft. Native Regression mit zwei Artikeln im real erzeugten und freigegebenen Beschaffungspaket, nativer Bestellung und Wareneingang des bepreisten Artikels ergänzt; erwartet 50 % statt 100 % bei fehlendem Null-EK-Artikel. Kandidaten-CI und GUI separat prüfen.

Authentifizierter GitHub-API-Zugriff; direkter Git-Checkout nicht möglich (DNS-Auflösung github.com fehlgeschlagen). Chromium und Playwright gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, kein authentifizierter Build-/Logzugriff. Keine lokale Odoo/PostgreSQL-Laufzeit. Keine historischen oder produktiven Datenänderungen. Die native Bestellaggregation, operative revisionsübergreifende Abrechnung und Kundenlieferscheine sind weiterhin nicht vollständig abgenommen.
