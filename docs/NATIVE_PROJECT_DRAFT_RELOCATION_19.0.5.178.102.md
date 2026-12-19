# Native Bestellentwurfszusammenführung – 19.0.5.178.102

14.12.2026, Entwicklungsbranch agent/leitfaden-gesamtstand.
Ausgang 07d7a55ddbe45693b1b465eff06ff9227d3a89d2. Beide GitHub-Workflows success:
49378171014 / 49378170664. Gelesene Jobs 151969194071,
151969193518 und 151969192946: 1164 Python-Tests, davon 6
übersprungen, 68 ausgeführte JavaScript-Prüfungen aus den vier
ausgewiesenen Gruppen, 365 native Odoo-Tests ohne Fehler, 5
PostgreSQL-Prüfungen und 2 Mindestbestandsproben PASS.
Die getrennte native Aggregationsdiagnose zeigt weiterhin
AssertionError: 7 != 3. Keine vollständige fachliche Abnahme.

## Operativer Eingriff

Im bereits vorhandenen Lieferanten-Zusammenführungsablauf werden
freie Lagerzusätze seit 178.99 geschützt verschoben; der andere
Pfad hat hingegen nur order_id geschrieben. Damit fehlte bei
Projekt- und normalen Entwurfszeilen derselbe Schutz der
vereinbarten Preise, Termine und Zeilenidentität gegen native
Odoo-19-Neuberechnung. Das ist ein Quellcodebefund, keine
Reproduktion an einem vorhandenen Kundenauftrag.

Der bestehende gesperrte, transaktionale Zusammenführungsablauf
verwendet jetzt für diese Zeilen ebenfalls den begrenzten nativen
Compute-Kontext und vergleicht den vollständigen relevanten
Konditions-/Zuordnungsstand vor und nach dem Schreiben.
Unversendete SAB-P-Entwürfe ohne Buchungshistorie sind Voraussetzung.
Abweichungen und unklare Bedarfsrückverweise brechen die
Zusammenführung im bestehenden Savepoint ab. Projektbedarfe
bleiben separat und ihre eindeutigen Rückverweise erhalten.
Keine neue Freigabestufe, keine ACL-Änderung, keine Migration,
keine Änderung bereits versendeter oder gebuchter Bestellungen.
Freie Lagerzusätze bleiben im bisherigen separaten Pfad.

## Nachweise / Grenzen

Lokal: 7 isolierte Tests des neuen Adapters erfolgreich,
einschließlich simulierter Preis-/Termin-/Mengen-/Steueränderungen,
Historien- und Zuordnungsschutz, Analytik und Compute-Kontext.
Syntax des neuen Adapters und der isolierten Tests geprüft.
Zwei vorhandene native Regressionen erweitert: individuelle
Konditionen einer verschobenen normalen Zeile und eine echte
Bedarfszeile im bisherigen Lagerzusatz-/Wareneingangs-/Retourentest.
Diese nativen Kandidatentests müssen im neuen CI-Lauf tatsächlich
ausgeführt werden; lokales Odoo nicht vorhanden.
SHA-basierter isolierter Arbeitsstand, kein direkter Git-Checkout
(DNS), GitHub-API verfügbar. Frühere parallele Entwicklungsaufgabe
deaktiviert laut aktueller Aufgabenübersicht. Chromium lokal
vorhanden, DNS-Auflösung von www.odoo.sh fehlgeschlagen,
keine authentifizierte Sitzung/Build-ID/Protokolle.
Kein Zugriff auf produktive oder historische Geschäftsdaten.

Die eigentliche Projektaggregation von sieben auf drei native
Bestellzeilen ist weiterhin offen. Dieses Paket ändert nicht
das einzelne Bedarfsmodell, sondern schützt die reale bestehende
Bestellzusammenführung. Nächster Schritt: Mehrfachallokation
mit durchgängiger Mengenbilanz und nativer E2E-Abnahme.
