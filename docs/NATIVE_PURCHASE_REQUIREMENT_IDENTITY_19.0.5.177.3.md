# Native Bestellpositionen – eindeutige Bedarfsidentität, 10.12.2026

Ausgangs-SHA c2d5a9024412762f6f4e0643ba0f6f147707fbab, Version 19.0.5.177.2.
Nur Entwicklungsbranch agent/leitfaden-gesamtstand.

## Operativer Befund und Korrektur

Die native Bridge prüfte vor dem Batch-create lediglich den Rücklink
odoo_purchase_line_id am Bedarf. Zwei Zeilen derselben noch unbestellten
Materialposition in einem create-Batch konnten deshalb beide die Vorprüfung
passieren. Auch ein fehlender oder veralteter Rücklink kann eine bereits
vorhandene aktive native Position verdecken.

Der vorhandene native Positionsguard prüft jetzt die vollständige effektive
Batch-Auswahl einschließlich Kontextdefaults. Wiederholte Bedarfsidentitäten
werden vor dem eigentlichen create abgewiesen. Nach Prüfung des Leserechts
am Bedarf folgt eine eng auf diese Identitäten beschränkte erhöhte Zählabfrage
nach aktiven nativen Bestellzeilen. Stornierte Bestellungen werden nicht
angerechnet; kein versteckter Datensatz wird an den Benutzer ausgegeben.
Unterschiedliche Bedarfe, auch desselben Artikels, und freie manuelle
Bestellzeilen bleiben zulässig. Keine Historienreparatur, keine Änderung der
Mengen, Kostenreferenzen, bestehenden Freigaben oder Lagerbuchungen.

Dies ist bewusst eine abgegrenzte operative Fehlerkorrektur, keine neue
Dispositionsengine. Direkte nachträgliche Linkänderungen und konkurrierende
Anlagen in verschiedenen Transaktionen sind nicht vollständig durch diese
Prüfung abgenommen. Keine neuen Transaktionssperren in diesem Patch.
Die gemeinsame Mindestbestandsauffüllung bleibt offen; die beiden strikten
Solltests müssen nach einer separaten, gesichert laufzeitgeprüften Korrektur
15 statt 20 Stück ergeben.

## Prüfungen

Ausgangs-SHA: GitHub-Schnelltests und Community erfolgreich, tatsächlich
gelesene Joblogs: 508 isolierte Python-Tests; 258 reguläre native Odoo-Tests
(alle 258 erwarteten Methoden gestartet, null Failures/Errors); fünf
PostgreSQL-Paralleltests erfolgreich. Beide separaten Mindestbestands-Solltests
weiterhin 20 statt 15, nicht als bestandene fachliche Tests zählen.
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48499756440),
[Community](https://github.com/spreyer-prog/sab-p/actions/runs/48499756463).

Lokaler isolierter Test des tatsächlichen Guard-Quelltexts mit ORM-Doubles:
elf Tests erfolgreich, fünf neue Prüfungen. Die fünf neuen Erwartungen
scheitern gegen die lokal rekonstruierte Fassung des Ausgangsguards (fünf
Failures). Syntax der drei lokal bearbeiteten/neuen Python-Dateien erfolgreich.
Alle drei neuen Git-Blobs stimmen mit den lokal geprüften Dateien überein.
Zwei neue echte Odoo-Regressionen in der verbindlichen CI-Auswahl:
Batch- und Kontextduplikat, gültige verschiedene Bedarfe sowie ein
künstlich fehlender Rücklink auf der synthetischen Testdatenbank.
Noch kein lokaler nativer Odoo-Test möglich; Community-Ausführung der
neuen SHA erforderlich. Keine allgemeine Laufzeit- oder Rollenabnahme.

Authentifizierte Browsersteuerung fehlt in dieser Ausführungsumgebung;
direkter Odoo.sh-Zugriffsversuch scheitert an DNS. Kein aktuelles
Odoo.sh-Log oder Buildstatus verifiziert. Der frühere Build 43715512
gehört nur zu 176.0. Keine Änderung an main oder Produktivdaten.
