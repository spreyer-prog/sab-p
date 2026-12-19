# Verlustfreier Ansichtswechsel bei Wareneingang – 19.0.5.178.204 (19.12.2026)

Ausgang 657e9e5d41842a3b8dab45a0bc94b5807e3245a9; ausschließlich agent/leitfaden-gesamtstand.

## Operative Änderung
Die beiden Schaltflächen für Einzelpositionen und Gruppierung erzeugten in .203 einen neuen Dialog mit sämtlichen offenen Mengen und verworfenem Lieferscheinbezug. Nach einer erfassten Teillieferung musste der Mitarbeiter alles erneut eingeben. Diese Änderung übernimmt Lieferscheinnummer, Datum, Liefermengen und eindeutig reversible Rückstellungen in den neuen Dialog. Sie prüft zuvor erneut native Zeilen, Snapshot, Firmen-/Buchungsrolle und exakte Gruppenzuordnung. Die Buchung selbst bleibt im unveränderten nativen, gesperrten Buchungspfad.

Beim Wechsel zurück zur Gruppierung wird die resultierende Verteilung pro nativer Bestellzeile sowohl für aktuelle Mengen als auch Rückstellpuffer exakt mit der vorherigen verglichen. Ist die individuelle Verteilung nicht darstellbar oder sind nur einzelne Mitglieder zurückgestellt, bleibt der Einzelmodus erforderlich; keine stille Umverteilung. Bei einer mehrdeutigen Gruppenübermenge zuerst auf offene Menge korrigieren und anschließend in Einzelansicht gezielt erfassen; Überlieferungsbestätigungen werden nach jedem Wechsel bewusst zurückgesetzt. Vollständig gelieferte Positionen werden nicht erneut als Buchungsziele angelegt. Nullmengen sind beim Wechsel zulässig, nicht beim Buchen. Keine Lager- oder Bestelländerung durch den Ansichtswechsel.

## Nachweise und Grenzen
Ausgang: GitHub Schnelltests [50484243763](https://github.com/spreyer-prog/sab-p/actions/runs/50484243763) und Community [50484243762](https://github.com/spreyer-prog/sab-p/actions/runs/50484243762) completed/success; tatsächliche Logs 1738 Python-Prüfungen, 21 Node-Subtests (zusätzlich isolierte Frontendprüfungen), Live-Matrix-GUI PASS. Separate projektübergreifende Aggregationsdiagnose 2 statt 1 weiterhin KNOWN_FAIL. Die Ausgangs-CI ersetzt keine Abnahme des Kandidaten.

Neun lokale isolierte Tests mit dem neuen Helfer und exakt per Git-Blob-SHA abgeglichenen bisherigen Gruppierungs- und Verteilungsdateien erfolgreich: Teilmengentransfer, manuelle Verteilung, Rückstellpuffer, gemischte Rückstellungen, geschlossene Position, Nullmenge, Übermenge, Dezimalraster und ungültige Daten. Bestehende native gemeinsame Wareneingangsregression um Wechsel, Lieferscheindaten, Rückstellung/Wiederherstellung, unveränderte native Mengen und veralteten Dialog erweitert. Native Kandidaten-CI noch offen.

Git-DNS und Odoo.sh-DNS fehlgeschlagen; Chromium 144 mit Playwright tatsächlich gesteuert, Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID, Enterprise-Logs oder lokale Odoo/PostgreSQL-Laufzeit. Keine Produktivdaten, keine historischen Änderungen, kein Merge/Force-Push.

Die neue Funktion verbessert die operative Wareneingangserfassung (Punkte 4/11), nicht die native Bestellerzeugung. Persistente Mehrfachallokation, deren End-to-End-Abnahme, revisionsübergreifende Nachtragsabrechnung und Enterprise-/Gesamtabnahme bleiben offen. Nächster Schwerpunkt: echte native Bestellaggregation bei neuer Bestellerzeugung einschließlich eigener Mengenidentitäten und unverändertem Retouren-/Restmengenpfad.
