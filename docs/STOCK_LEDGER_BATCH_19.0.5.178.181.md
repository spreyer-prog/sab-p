# Atomare SAB-P-Lagerjournal-Sammelbuchung – 18.12.2026

Ausgang: `e13dbd8da80d168e57b6c77886c498481a4ac81b`, Modul 19.0.5.178.180, ausschließlich `agent/leitfaden-gesamtstand`.
[Schnelltests 50280603701](https://github.com/spreyer-prog/sab-p/actions/runs/50280603701)
completed/success; Joblog tatsächlich gelesen: 1621 Python-Tests OK, JavaScript-Job
success. Der letzte native Modellstand .180 (anderer Commit f1a2b7e5) ist durch
[Community 50271191223](https://github.com/spreyer-prog/sab-p/actions/runs/50271191223)
mit 407 regulären Tests ohne Fehler, 2 Mindestbestandsproben und den beiden
separaten Aggregationsdiagnosen belegt. Für den Ausgangscommit e13dbd8 läuft kein
eigener Community-Workflow; der neue Modellcommit benötigt neue Nachweise.

## Reproduzierter Fehler und Korrektur

Die tatsächliche model_create_multi-Implementierung von sab.stock.movement
prüfte jede Zeile gegen den gleichen bisherigen Journalbestand und erzeugte
erst danach alle vorbereiteten Zeilen. Zwei Reservierungen von jeweils 6 bei
10 verfügbaren Stück, zwei Entnahmen oder zwei überhöhte Freigaben konnten so
die Einzelprüfung bestehen. Ein Zugang und eine anschließende Entnahme in
derselben Sammelanlage verwendeten beim gewichteten EK noch den alten Bestand.

Der neue Modellcode nutzt bei mehreren Zeilen eine gemeinsame Savepoint-Grenze
und die bestehende Prüfung pro Zeile unmittelbar vor der Anlage über super().
Folgezeilen berücksichtigen damit die tatsächlich angelegten früheren Zeilen
einschließlich der gespeicherten Werte. Bei einem Fehler wird die gesamte
Sammelbuchung zurückgerollt, auch wenn der Aufrufer den Fehler abfängt.
Einzelanlage und leere Liste behalten die bisherige native create-Schnittstelle.
Kein zusätzlicher Bestandsschreibpfad, keine Veränderung der Buchungshistorie,
kein neues sudo und keine Änderung der bisherigen Bestandsdomäne. Keine Aussage
über Paralleltransaktionen zwischen unabhängigen Aufrufen oder physische
Odoo-Quants: dieses Paket korrigiert das bestehende SAB-P-Lagerjournal innerhalb
eines Sammelaufrufs.

## Nachweise

8 isolierte Python-Prüfungen an den tatsächlichen Methodenkörpern: Ausgang 5
Failures und 1 Error; Kandidat 8/8 erfolgreich. Lokale Syntax der Methodenkörper
und der zwei neuen Testdateien erfolgreich. Git-Blob der Ausgangsmethode im
isolierten Klassenausschnitt c1b975849888eceb5ff9363b4cddd5f16e61e0e7,
Kandidat a080a06b5b6dc472f9ce04fe75c2cfc5898408ec; beide gegen die tatsächliche
GitHub-Datei bzw. Kandidatentransformation geprüft. Isolierter Testblob
6e0e71a0c32b81ceddc8bed9031fa9afe1e82cf8, native Testdatei
24015595fe3dc68b54c0cbcad187486bea93296d.
Drei neue echte ORM-Regressionen in der verpflichtenden Community-Auswahl;
deren Ausführung und die vollständige Kandidaten-CI sind noch nachzuweisen.
Keine lokale Odoo-/PostgreSQL-Laufzeit. Kein Produktivzugriff.

## Restumfang

Die native Bestellaggregation bleibt laut dem erneut gelesenen .180-Log bei
KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Die persistente
Materialallokation ist im aktuellen Modell ausdrücklich ein Singleton-Adapter.
Für die echte Mehrfachallokation müssen Bestellerzeugung, gegenseitige
Bedarfszuordnung, bedarfsspezifische Stock-Moves, Restmengen-/Retourenberechnung,
Storno, Mindestbestandsabgleich und Rechnungszuordnung gemeinsam umgestellt
werden. Dieses Paket stellt diese Aggregation nicht her. Die Nachtragsübersicht
kennzeichnet dokumentierte Kundenbeauftragung ausdrücklich noch nicht als
Rechnungsfreigabe; revisionsübergreifende Nachtragsabrechnung bleibt offen.

GitHub-API verfügbar. Git ls-remote und Odoo.sh-HTTP scheitern an DNS;
Chromium 144 gestartet, Navigation nach 18 Sekunden ohne DOM beendet.
Keine nutzbare authentifizierte Sitzung, keine Build-ID/Enterprise-Logs.
Die Ausgangs-SHA besitzt keine abrufbaren kombinierten Odoo.sh-Statuschecks.
Der offene Odoo.sh-PR wird nicht verändert. Keine Änderung an main, kein Merge,
kein Force-Push, keine zusätzliche Automation.
