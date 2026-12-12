# Artikel-Ampel – monotone Bestellmitgliedschaftsrevision (19.0.5.137.0)

Stand 08.12.2026. Ausgangs-HEAD `1fa1b979d2c037335dd4be8869c6517ebe5bb733`. GitHub-Schnelltests 48056264921 und Community-Integration 48056264967 erfolgreich. Odoo.sh-Build 43547919: 461 Tests, 0 failed, 0 errors; exakte SHA-Zuordnung offen, kein Odoo.sh-Status am Ausgangscommit.

## Implementierung

Eine separate, serverseitig geschützte Revision am nativen Bestellkopf wird bei tatsächlichem Anlegen, Löschen, Verschieben oder explizitem Wechsel des Positions-/Texttyps monoton erhöht. Quell- und Zielbestellung werden berücksichtigt. Unveränderte Zuordnung, reine Mengen- und Textänderungen erhöhen die Mitgliedschaftsrevision nicht (Mengen werden bereits durch die Positionsrevision abgedeckt). Die Kopf- und Positionssperren werden bei expliziten Mitgliedschaftsänderungen in ID-Reihenfolge angefordert; der SQL-Update des Metadatenfelds erzeugt eine echte neue Kopfzeilenversion. Unter Repeatable Read soll damit ein Resolver mit einem vor der Änderung etablierten Snapshot nicht nur eine unveränderte Kopfzeile sperren können. Keine clientseitige Revisionsvorgabe, kein Kontextbypass, keine Änderung von Preisen, Mengen, Bestellzuständen oder Lagerbuchungen.

## Tests und Grenzen

Sechs isolierte Delta-Tests sowie Syntaxprüfung der drei neuen Python-Dateien lokal erfolgreich. Drei neue Odoo-Tests einschließlich Kontextstandard, Rückverschiebung und Revisionsschutz sind in die gezielte Community-CI aufgenommen, aber lokal mangels Odoo/PostgreSQL nicht ausgeführt. Neue Spalte mit Standardwert 1; keine fachliche Migration oder nachträgliche Genehmigung. Unveröffentlichte parallele Arbeitsstände sind nicht einsehbar; vorhandener offener PR 1 ist ein Odoo.sh-Rebase-PR und bleibt unverändert.

Keine Bestell-/Versandsperre aktiviert. Native/Enterprise-Erweiterungen, implizite ORM-Änderungen außerhalb der expliziten Mitgliedschaftsfelder, Kaskaden, Datenbank-Paralleltransaktionen (Insert/Move/Delete/Confirm, NOWAIT/Retry), Upgrade bestehender Daten und vollständige Gruppenfreigabe bleiben vor Aktivierung zu prüfen. Die tatsächliche Bestellaktion muss die gesperrte Mitgliedschaft und die Revision im selben Transaktionskontext verwenden. Die Revision wird noch nicht im operativen Gruppenschlüsselresolver eingesetzt.
