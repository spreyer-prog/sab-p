# Artikel-Ampel – kanonischer Gruppenfreigabeschlüssel (19.0.5.135.0)

Stand 08.12.2026. Ausgangs-HEAD `9176a9a422b2acd10bd909336b42c9e0c2175803`. GitHub-Schnelltests 48036210907 und Community-Integration 48036210694 erfolgreich. Odoo.sh-Build 43547919: übermittelter Logausschnitt meldet 0 failed, 0 error(s) of 461 tests; die Zuordnung zum exakten SHA fehlt, daher kein Integrationsnachweis für diesen Ausgangscommit oder die neue Version. Veröffentlichte Agentenbranches und offener PR geprüft; unveröffentlichte Arbeitskopien sind nicht einsehbar.

## Implementierung

Die reine Python-Funktion `group_approval_keys` verwendet die Summenregel aus 19.0.5.134.0 und liefert für freigabepflichtige Artikelgruppen eine Rolle und ein kanonisches versioniertes JSON. Es enthält Firma, Bestellung, Produktvariante, Regelrevision, Bestellrevision, zukünftige monotone Mitgliedschaftsrevision, Referenzeinheit, Ampel und Höchstmenge, exakte Gesamtmenge und sämtliche sortierten Positionen mit Mengen, Positionsrevisionen und vollständigen Mengeneinheitenketten. Mengen werden als exakte rationale Zahlen serialisiert. Eine andere Aufteilung mit derselben Summe oder eine neue Revisionsnummer ergibt einen anderen Schlüssel. Widersprüchliche Revisionen oder Zuordnungen werden abgewiesen, auch bei grünen Gruppen. Die Reihenfolge der Eingabe und unbedeutende Dezimalnullen ändern den Schlüssel nicht.

Die Mitgliedschaftsrevision muss später durch die ORM-Schreibpfade monoton gepflegt werden; sie ist noch kein vorhandener Datenbankwert. Sie ist bewusst bestellungsbezogen: Mitgliedschaftsänderungen können mehrere Gruppen invalidieren. V2-Einzelentscheidungen erhalten kein neues Freigaberecht. Es werden weder Anträge noch Bestell-/Versandübergänge geändert. Kein Zugriff auf Produktivdaten und keine Änderung historischer Vorgänge.

## Prüfungen

Beide neuen Python-Dateien lokal kompiliert. Sechs isolierte Tests erfolgreich nach Korrektur eines doppelt vergebenen Test-Arguments; Abhängigkeiten aus dem Ausgangscommit anhand ihrer Git-Blob-SHAs verifiziert. Kein lokaler Odoo-/PostgreSQL-Test. Nächster Schritt: Mitgliedschaftsrevision und vollständigen Positionssatz transaktionssicher erfassen; anschließend Gruppenanträge/Entscheidungen und verbindliche Bestell-/Versandprüfung mit realen Paralleltransaktionen testen.
