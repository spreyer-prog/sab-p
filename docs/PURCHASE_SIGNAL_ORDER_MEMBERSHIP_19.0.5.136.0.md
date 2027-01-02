# Artikel-Ampel – vollständige Bestellpositionsabfrage (19.0.5.136.0)

Stand 08.12.2026. Ausgangs-HEAD `fdfbcab53bdd915490054e8a25db32343eba1a9f`. GitHub-Schnelltests 48045855804 und Community-Integration 48045855279 erfolgreich. Kein Odoo.sh-Commitstatus. Übermittelter Build 43547919: 461 Tests, 0 failed, 0 errors; exakte SHA-Zuordnung weiterhin offen. Veröffentlichte Agentenbranches und offene PR-Suche geprüft; unveröffentlichte Arbeitsstände sind nicht einsehbar.

## Implementierung

Der private Resolver `purchase.order._sab_locked_signal_groups()` nimmt Bestellungen statt ausgewählter Einzelpositionen entgegen. Nach Flush/Cache-Invalidierung sperrt er Bestellköpfe und sämtliche im Transaktionssnapshot sichtbaren Positionszeilen in ID-Reihenfolge mit NOWAIT. Die bestehende Sperrlogik schützt Artikel und Mengeneinheiten. Eine erneute Mitgliedschaftsabfrage sowie ORM-Leserechte und Bestellzuordnung werden geprüft. Textzeilen werden gesperrt, aber nicht als Artikelbedarf gezählt. Bestellungen bleiben getrennt. Mengen werden exakt rational aus den vorhandenen Dezimalwerten und UoM-Faktoren umgerechnet (beispielsweise drei Drittel = eins), statt je Zeile aufzurunden. Die Summenregel akzeptiert deshalb positive Fraction-Werte.

## Grenzen und Nachweise

Fünf isolierte SQL-Vertrags-/Mengenprüfungen erfolgreich (AST-Funktionsausschnitte; keine echte Datenbank), neue Modell- und Testdatei sowie Ausschnitt der zwei neuen Odoo-Testmethoden lokal kompiliert. Die vollständige Modulinstallation, Odoo-Tests, echte Rechteprüfung und Paralleltransaktionen sind noch nicht ausgeführt. Die Methode erteilt keine Freigabe und wird noch nicht im Bestell-/Versandpfad aufgerufen. Unter Repeatable Read können neu eingefügte Zeilen außerhalb des Snapshots liegen. Darum muss jede Mitgliedschaftsänderung (Anlegen, Löschen, Verschieben, Rückänderung, Wechsel Text/Artikel) die monotone Bestellmitgliedschaftsrevision ändern; anschließend muss die gesamte Prüfung einschließlich Übergang unter denselben Sperren erfolgen. Keine Änderung an historischen Geschäftsdaten oder Bestellübergängen, keine Migration. Keine Aktivierung der Artikelsperren.

Nächster Schritt: monotone Mitgliedschaftsrevision und sichere Schreibpfade mit konkurrierenden Transaktionstests; anschließend Gruppenfreigabe und operative Sperren.
