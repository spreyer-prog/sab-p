# Artikel-Ampel – Prüfung geschützter Entscheidungen für ausgewählte Positionen (19.0.5.133.0)

Stand 08.12.2026. Ausgangs-HEAD c706b2ecaa766adf6618925f1b53d5e83087a962. GitHub-Schnelltests 48016864177 und Community-Integration 48016864149 erfolgreich. Kein Odoo.sh-Commitstatus. Veröffentlichte Agentenbranches und offener PR geprüft; unveröffentlichte Arbeitskopien sind nicht einsehbar.

## Funktionspaket

Die private Methode `purchase.order.line._sab_assert_signal_approvals()` ermittelt die aktuellen Positionsschlüssel mit der vorhandenen Datenbanksperre und Cache-Aktualisierung. Jede übergebene Position muss im Ergebnis vertreten sein; nicht freigabepflichtige Positionen benötigen keinen Antrag. Für alle freigabepflichtigen Positionen werden die geschützten Entscheidungen gesammelt anhand ihrer SHA-256-Referenzen gesucht. Der Digest ist lediglich Suchindex: maßgeblich sind der vollständige aktuelle V2-Schlüssel, genehmigter Endzustand, die vier Snapshot-IDs, passende notwendige Rolle und dokumentierte Entscheidung. Fehlende, alte, offene oder abgelehnte Entscheidungen blockieren die Prüfung. Keine Freigabe über Kontext, kein Schreiben von Anträgen, Bestellungen oder Lagerdaten. Die interne Audit-Abfrage verwendet sudo ausschließlich nach der bestehenden Zugriffs-/Scopeprüfung; keine Offenlegung von Antragsgründen oder anderen geschützten Daten.

## Abgrenzung und Risiken

Noch keine Aktivierung in Bestellbestätigung, Freigabe, direktem Zustandswechsel oder Versand. Die Methode prüft nur die übergebene Positionsmenge, keine Garantie der vollständigen Bestellmitgliedschaft bei parallelen Einfügungen/Umhängungen/Löschungen. Vor Aktivierung muss jede betroffene Bestellung mit allen Positionen transaktionssicher geprüft werden (inklusive native ORM-/API-Wege, Mailqueue und direkter Bestelldokumentausgabe). Revisionsmodell und Sperren müssen dies gemeinsam absichern; keine alten Buchungen rückwirkend sperren oder verändern. Gelbe Höchstmenge je Positionsschlüssel ist bisher keine produktübergreifende oder positionsübergreifende Summenprüfung. Aufteilen desselben Artikels darf später keine unbeabsichtigte Umgehung ermöglichen. Keine pauschale zweite technische Freigabe.

## Tests

Fünf isolierte Tests mit Mock-ORM und Mock-Key-Serialisierung gegen den tatsächlichen neuen Methodenkörper lokal bestanden. Key-Encoding besitzt separate bestehende Tests. Methodenkörper, Testdatei und zwei neue Odoo-Testmethoden als Klassenausschnitte lokal kompiliert. Vollständiger Modulimport und echte Datenbankausführung erst in GitHub CI; Odoo.sh-Abnahme separat offen. Neue Odoo-Regressionen in der bereits ausgewählten Klasse TestPurchaseSignalRequest prüfen echte geschützte Entscheidungen, Rot/Grün, fehlende Freigaben, Mengenrevision, Ablehnung, mehrere Positionen und Kontextumgehungsversuch. Beide Fälle bleiben im Entwurf. Keine lokale Odoo-Laufzeit und kein Zugriff auf Odoo.sh-Buildlogs.
