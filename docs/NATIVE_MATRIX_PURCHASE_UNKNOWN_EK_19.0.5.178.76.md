# Einkaufs-Materialmatrix: unbekannte EK (19.0.5.178.76)

Stand 13.12.2026. Ausgangsbasis: `155ea34e96ea5c30911a61ee17b979b7fe0ab18d` (19.0.5.178.75).

## Operative Korrektur
Die Einkaufsbearbeitung darf eine aktive positive Menge mit EK 0 nicht als kostenlose Beschaffung oder als Einsparung darstellen. Die detaillierte Schrank-/Positions-/Projektvorschau kennzeichnet solche Kosten und davon abhängige Deltas als nicht erfasst. Bekannte Teilbeträge, optionale Beträge und vollständig bekannte Vergleiche bleiben sichtbar; positive Abweichungen rot, negative grün. Bei unvollständigen Preisen im ursprünglichen, aktuellen oder Referenzstand blendet das native Dialogformular die kompakten numerischen Beträge und Deltas konservativ aus und verweist auf die Detailvorschau. Die bisherige numerische Modell-/Buchungslogik, Eingabefelder, Freigaben, historischen Referenzen und Angebotsbasis werden nicht verändert. Keine zusätzliche Freigabestufe. Keine Datenmigration.

## Prüfungen
Ausgangs-SHA: GitHub Schnelltests 49137410553 erfolgreich (991 Python-Tests, 3 übersprungen; 76 JS-Prüfungen); native Community-Integration 49137410530 erfolgreich (346 native Tests ohne Fehler, 5 PostgreSQL-Paralleltests, 2 Mindestbestandsproben). Separate native Bestellaggregationsprobe weiterhin 7 statt 3 Positionen, trotz grünem Hauptworkflow.
Kandidat: sechs lokal isolierte Prüfungen des neuen Anzeigehelfers erfolgreich; bestehende reine Rechenfunktionen aus dem gelesenen Quellcode rekonstruiert. Neue native Regression für fehlenden EK in einem von zwei Verteilern, Rückkehr zum bekannten EK und unveränderte Referenzen ergänzt. Native Kandidatenabnahme und GUI-Abnahme noch offen.

GitHub-Schnittstelle erreichbar; direkter Git-Zugang wegen DNS nicht verfügbar. Chromium/Playwright startete, Odoo.sh-Navigation meldete ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Serverlogs verifiziert. Keine lokale Odoo-/PostgreSQL-Runtime. Keine historischen oder produktiven Datenänderungen.

## Offene Arbeit
Native Bestellaggregation: der Erzeuger erstellt je Materialbedarf eine Bestellposition; Bestellposition und native Lagerbewegung besitzen singuläre Bedarfszuordnungen. Eine bloße Gruppierung würde interne Zuordnungen gefährden. Mehrfachallokationen müssen im nativen Bestell-, Wareneingangs- und Retourenpfad durchgängig erhalten bleiben. Gesamtabnahme weiterhin offen.
