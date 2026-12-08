# Gesperrter Gruppenfreigabeschlüssel (19.0.5.138.0)

Stand 08.12.2026, Ausgangs-HEAD `5511597a898ae8a180eb607f2caad25e8bb9ff95`. GitHub-Schnelltests 48065527575 und Community-Integration 48065527719 erfolgreich. Kein Odoo.sh-Status am Ausgangscommit.

Der private Resolver erzeugt Summen und Gruppenfreigabeschlüssel aus demselben gesperrten vollständigen Bestellstand. Er verwendet die echten Regel-, Positions-, Bestell- und Mitgliedschaftsrevisionen sowie beide Mengeneinheitenketten und exakte Referenzmengen. Der bisherige Aggregatresolver bleibt als kompatibler Wrapper erhalten. Notizzeilen sind keine Mengenpositionen, ihre Mitgliedschaftsänderung erhöht jedoch die konservative Bestellrevision. Keine Persistenz, keine operative Bestellsperre, keine Änderung von Preisen, Mengen oder Lagerbuchungen.

Drei isolierte Adaptertests mit simulierten ORM-Datensätzen und Syntaxprüfung des Resolvers sowie der neuen Testmethoden lokal erfolgreich. Zwei Odoo-Regressionstests in der bereits ausgewählten Testklasse ergänzt: Mitgliedschaftsänderung und Rückänderung bei gleicher Gesamtsumme sowie Mengenverteilung und Rückänderung. Lokal nicht ausgeführt. Die bisherigen isolierten Schlüsselfunktionstests bleiben bestehen. Die getesteten Adapterdaten sind Simulation, kein ORM- oder Transaktionsnachweis.

Weiter offen: persistente Gruppenentscheidungen, alle Bestell- und Versandwege, implizite ORM-Mitgliedschaftsänderungen, konkurrierende Datenbanktransaktionen, Upgrade und Odoo.sh-Enterprise-Abnahme. Odoo.sh-Build 43547919 (461 Tests, keine Fehler) hat keine eindeutige SHA-Zuordnung. Kein Zugriff auf Produktivdaten. Nicht veröffentlichte parallele Arbeitsstände nicht einsehbar.
