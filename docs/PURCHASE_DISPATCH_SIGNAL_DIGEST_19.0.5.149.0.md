# Versand-Signalstand 19.0.5.149.0 – 09.12.2026

Ausgangscommit `4e7e6bc980e6978625bc90cafa163616934b8e32`. Die beiden GitHub-Workflows der Version 19.0.5.148.0 sind erfolgreich: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48192599969), [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48192600018). Kein Odoo.sh-Commitstatus gemeldet.

## Fachlicher Grund

Ein Vergleich der Freigabeschlüssel reicht nicht aus, um den Signalstand einer verzögert versendeten Bestellung zu erkennen. Grün und Gelb innerhalb der Grenze haben keine Freigabeschlüssel; eine Änderung von zwei auf drei Stück könnte daher beim bloßen Vergleich leerer Freigabeschlüssellisten unsichtbar bleiben.

Der neue reine Helfer `dispatch_signal_digest` bildet den vollständigen Artikel-Signalstand genau einer Bestellung einschließlich aller grünen und gelben Gruppen, exakter Mengen, Positions-, Regel-, Einheiten-, Bestell- und Mitgliedschaftsrevisionen ab. Die Identität und Revision des Bestellkopfs werden auch bei leerer Mitgliedschaft berücksichtigt. Widersprüchliche Zuordnung, ungültige Revisionen, doppelte Mitglieder und ungültige Mengen werden abgewiesen. Die bisher gespeicherten Gruppenfreigabeschlüssel behalten exakt ihr Format.

## Grenzen und Folgepaket

- Der Helfer setzt serverseitig vollständig und unter Sperre ermittelte Mitglieder voraus. Er wird noch nicht im ORM, Composer oder SMTP-Pfad aufgerufen.
- Der Digest ist keine Berechtigung und kein Beweis, dass eine Freigabe erteilt wurde. Preis, Lieferant, Lieferanschrift, Währung, Zahlungs-/Lieferbedingungen, Beschreibung, Darstellung, Mailinhalt, Empfänger und tatsächliche PDF-Bytes sind nicht vollständig durch den Signalstand abgedeckt.
- Nächster Schritt: gesperrten vollständigen Signalstand aus dem bestehenden Resolver ableiten und einen getrennten Beleginhaltsstand einschließlich Dokumentinhalt und Empfängern binden; anschließend geschützte persistente Versandzuordnung und erneute Prüfung im tatsächlichen Queue-Pfad. Keine Ableitung allein aus frei beschreibbaren Mailfeldern oder Kontextwerten.
- Änderung nach Queue-Einreihung, Löschung/Ersetzung der Anlage, erneute Freigabe bei veralteter Anlage, Teilversand, Retry, konkurrierende Transaktionen, Standardmails, interne Notizen und historische Bestellungen sind getrennt zu prüfen. Keine echten SMTP-Sendungen im Test. Bereits ausgelieferte Dokumente können nicht nachträglich zurückgeholt werden.
- Keine Buchungs-, Bestell-, Angebots- oder Lagerhistorie geändert; keine neue operative Sperre, keine zweite Technikfreigabe.

## Tests

In isoliertem lokalem Arbeitsverzeichnis wurden die drei Quellmodule und der vorhandene Gruppenschlüsseltest zunächst anhand ihrer Git-Blob-SHAs mit dem Ausgangscommit abgeglichen. Python-Syntaxprüfung der lokalen Module und Tests bestanden; 6 neue Digest-Tests und 6 bisherige Gruppenschlüsseltests erfolgreich. Neue Tests laufen über die vorhandene Quickcheck-Discovery. Keine lokale Odoo-/PostgreSQL-Laufzeit; kein Enterprise-Upgrade oder paralleler Datenbanktest nachgewiesen. Neue GitHub-CI und Odoo.sh bleiben separat zu prüfen.
