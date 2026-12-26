# Gemeinsame physische Fehlmengendiagnose – 19.0.5.172.0

Stand 10.12.2026. Ausgangs-HEAD `0c83639b3827bd5c793591fc522133dc6c27c01e`.
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48436109554)
und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48436109491)
erfolgreich. Das Community-Joblog meldet 0 failed, 0 error(s) of 230
tests und die zusätzliche PostgreSQL-Prüfung Ran 5 tests / OK.
Kein Odoo.sh-Commitstatus.

Die neue rein lesende Diagnose verbindet die aktuelle gespeicherte
Lagerzuordnungsrevision, native Quant-Evidenz, native Reservierungszuordnung
und die sichtbare historische SAB-P-Reservierungsevidenz. Alle ausgewählten
Bedarfe müssen demselben Lager-/Firmen-/Produkt-/Einheitenbereich angehören.
Keine automatische Lagerwahl, keine neue Freigabe und keine Schreiboperation.

Beispiel: 10 physisch vorhanden, davon 3 für Bedarf A und 1 anderweitig
reserviert. A benötigt 7, B benötigt 5. Die unreservierten Restbedarfe sind
4 und 5. Der gemeinsame freie Bestand von 6 reduziert die Summe 9 nur
einmal auf 3 physische Fehlmenge; nicht zweimal je Position. Es wird keine
Rangfolge oder Bestellmengenzuordnung pro Projekt erfunden.

Bei unzugeordneten/überhöhten Reservierungen, negativen oder widersprüchlichen
Quantwerten, nicht passender nativer Evidenz und jeder sichtbaren historischen
Reserve-/Release-Zeile (auch Saldo null) wird die Diagnose abgelehnt. Die
historische Prüfung ist produktweit und bewusst konservativ, keine Behauptung,
dass andere Firmen/Lager betroffen sind. Für reale Bestandsdaten ist eine
explizite historische Zuordnung erforderlich.

Acht lokale isolierte Tests einschließlich Adapter-Doubles und Python-Syntax
bestanden; beide geprüften Python-Blobs stimmen exakt mit dem GitHub-Blob
überein. Schnelltests finden die neue Testdatei automatisch. Kein lokaler
Odoo-/PostgreSQL-Test für den neuen Adapter. Die vorherige PostgreSQL-Prüfung
belegt lediglich die private Sperrtabelle.

Vor operativer Verwendung fehlen vollständige serverseitige Bedarfserfassung
(auch nicht ausgewählte Anforderungen), eindeutige historische Zuordnung,
gemeinsame Sperrreihenfolge und Teilnahme nativer Schreibpfade, echte
ORM-Regressionen, Verbindung zur bestätigten/bedingten Einkaufsdeckung und
eine fachlich definierte Zuordnung des freien Pools auf Bedarfe.
Sichtbare Records sind kein Vollständigkeitsnachweis. Keine operative
Bestellmengenänderung; keine Produktivdaten, keine zweite Technikfreigabe.
