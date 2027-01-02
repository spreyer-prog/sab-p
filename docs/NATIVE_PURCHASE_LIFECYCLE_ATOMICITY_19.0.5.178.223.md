# Native Bestelllebenszyklus-Transaktionsgrenze – 19.0.5.178.223

20.12.2026; ausschließlich agent/leitfaden-gesamtstand; Ausgang 54f2deee5be37b566a7bbde7f8218ebb9d10ce44.

## Ausgangsnachweis

GitHub Schnelltests 50603960078 success (1875 isolierte Python-Prüfungen,
JavaScript-Job success); Community 50603960120 success, tatsächlich gelesener
Job 156144976873: 0 Fehler/0 Ausnahmen bei 431 regulären Odoo-Tests,
8 PostgreSQL-Tests, zwei Mindestbestandsproben ohne Fehler. Matrix-GUI
einschließlich Technik/Einkauf, Austausch, Entfernung und Lieferantenzuordnung
PASS. Die separat ausgeführten Aggregationsproben bleiben KNOWN_FAIL
(7 statt 3 sowie 2 statt 1). Kein vollständiger fachlicher Erfolg.

## Operative Änderung

Die vorhandenen nativen Aufrufketten können erst nach Bestellstatus,
Lagerbewegungen oder bereits gelöschten Zeilen die SAB-Bedarfsverknüpfungen,
Bestellmitgliedschaftsrevision oder Auditdaten verarbeiten. Bei einem
vom serverseitigen Aufrufer abgefangenen späten Fehler muss die gesamte
Aktion zurückgerollt werden. Der zuletzt registrierte Model-Adapter umschließt
Bestellbestätigung, direkte Freigabe, Storno sowie native Bestell- und
Positionslöschung für SAB-P mit einer eigenen Savepoint-Grenze. Auch ein
gemischter Aufruf mit mindestens einer geschützten Bestellung bleibt
einheitlich atomar. Nicht-SAB-P-Aufrufe bleiben unverändert. Bestehende
Rollen-, Freigabe-, Mengen-, Lager- und Historienregeln werden weder
umgangen noch verändert. Keine automatische Altdatenreparatur.

## Prüfungen und Grenzen

Fünf isolierte lokale Tests der tatsächlichen neuen Wrapper bestanden.
Vergleich mit transparentem Pass-through ohne neue Savepoints:
zehn fehlgeschlagene Assertions/Subtests (synthetische Transaktionsdoppel,
keine native Fehlerreproduktion). Python-Syntax der neuen Dateien und
eingefügten nativen Testmethoden geprüft. Drei echte Odoo-Regressionen
ergänzt (späte Fehler nach Bestellstatus-/Bedarfssynchronisation,
Storno/Bedarfslösung und Positionslöschung/Mitgliedschaftsrevision).
Sie wurden hier nicht in Odoo ausgeführt; Kandidaten-CI muss gesondert
geprüft werden. Kein lokaler vollständiger Checkout oder Odoo/PostgreSQL.
GitHub-API verfügbar; direkter Git-/Odoo.sh-DNS fehlgeschlagen,
Chromium 144 tatsächlich gestartet, Navigation ERR_BLOCKED_BY_ADMINISTRATOR.
Kein authentifizierter Odoo.sh-Zugang, Build oder Installations-/Serverlog.
Keine Änderungen an Produktivdaten, main, keine historische Buchungskorrektur.
Kein Merge, kein Force-Push. Die echte projektübergreifende Mehrfachallokation
und revisionsübergreifende Abrechnung bleiben offen; dieses Paket ist
kein Aggregationsnachweis.
