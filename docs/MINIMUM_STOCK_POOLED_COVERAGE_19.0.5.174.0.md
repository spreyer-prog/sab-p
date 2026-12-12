# Gemeinsame Deckungsdiagnose – 19.0.5.174.0

Stand 10.12.2026. Ausgangs-HEAD `c286cc9259733a0d54dd444b3642b1a6fe400992`.
Beide GitHub-Workflows erfolgreich:
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48453891919),
[Community](https://github.com/spreyer-prog/sab-p/actions/runs/48453892206).
Kein Odoo.sh-Commitstatus.

Die private Lesekette verbindet den serverseitig ermittelten Bedarf und die
physische Fehlmenge mit den vorhandenen nativen Zugangs- und RFQ-Adaptern.
Zugänge mit Bedarfsbindung werden nur dem betreffenden Restbedarf zugerechnet;
der überschüssige Teil bleibt separat und wird nicht als frei verfügbar
angenommen. Erst danach wird der freie gemeinsame Pool einmal berücksichtigt.
Bestätigte und bedingte (inklusive RFQ) Deckung bleiben getrennt. Rückstände
derselben Bestellposition dürfen über unterschiedliche Bewegungen eingehen;
doppelte Bewegungen, doppelte RFQ-Zeilen und widersprüchliche Positionen,
Köpfe, Geltungsbereiche und Bedarfsbindungen werden abgewiesen.
Der Mindestbestandswert stammt aus dem Produktstamm; kein Auffüllauftrag.

Beispiel: 9 unreservierter Bedarf, 6 frei, 2 bestätigter Zugang und 2 RFQ:
physische Fehlmenge 3, bestätigte Unterdeckung 1, bedingte Unterdeckung 0,
bedingt frei 1. Keine Mengenänderung und kein Lagerreservierungsauftrag.

Acht isolierte Regressionstests (einschließlich Adapter-Doubles) und
Python-Syntax der beiden neuen Dateien erfolgreich geprüft.
Keine Odoo-Laufzeit lokal. Die vorhandene Bedarfs-/Scope-Ermittlung blockiert
weiterhin bestellte oder historisch gebundene Bedarfe; die reine Rechenlogik
für solche Fälle ist kein Nachweis ihrer ORM-Integration. Die Leser beweisen
keine vollständige Sicht auf alle Zugänge, RFQs und historischen Spiegel.
Mindestbestand je Lager/Variante, vollständige Ledger-Reconciliation und
gemeinsame Sperrteilnahme aller Schreibwege bleiben vor operativer Verwendung
zu klären. Keine Änderung der bisherigen Bestell-, Material-, Freigabe- oder
Buchungslogik, keine Migration, kein Produktivzugriff.
