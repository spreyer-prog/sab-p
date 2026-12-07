# Verbindlicher Sollprozess – Technische Materialauswahl nach Auftrag

Stand 07.12.2026. Ergänzung zum `docs/LEITFADEN_GESAMTSTAND.md`, fachliche Präzisierung der Phasen A–D.

## Grundprinzip

Eine beauftragte Angebotskalkulation erzeugt **nur eine unverbindliche technische Materialvorschlagsliste**. Das kalkulierte Material ist die **unveränderliche wirtschaftliche Referenz**; es darf ohne technischen Abgleich nicht automatisch zur tatsächlichen Lieferantenbestellung werden.

## Rollen und Reihenfolge

1. **Auftrag erhalten:** Angebot mit Artikeln, Bauteilen, Mengen, kalkulierten EK, Hilfsmaterial und Preis-Snapshots einfrieren. Bestehende Angebotswerte, LV-/NTG-Zuordnungen und Kundenpreise nicht umschreiben.
2. **Technische Vorschlagsliste:** Pro physischem Schrank bzw. Verteiler den kalkulierten Materialvorschlag mit seiner Herkunft (Angebotsposition, Kalkulationsartikel, LV/NTG) erzeugen; noch **keine** verbindliche Freigabe und **keine** Lieferantenbestellung.
3. **Technische Detailauswahl:** Ein berechtigter technischer Benutzer wählt die tatsächlich erforderlichen Odoo-Produkte / Lieferantenartikel aus; kann Positionen ersetzen, hinzufügen, entfernen und Mengen gezielt verändern. Technische Eigenschaften und Austauschbegründungen optional, für sicherheitsrelevante Substitutionen verpflichtend. Keine automatische Mengenzuordnung anhand von Texttreffern; jeder Schrank/Verteiler und jede LV-Position bleibt zugeordnet.
4. **Live-EK-Vergleich:** Gegen die fixierte Angebots-Ausgangsbasis kalkulierten Material-EK, aktuellen technischen EK, absolute und relative Differenz kontinuierlich berechnen – für **jede Position**, **jeden Schrank**, **gesamtes Projekt**. Zusätzliche/entfallene Positionen explizit mit EK 0 auf der fehlenden Seite zeigen; fehlende Stammdaten-EK als **ungeklärt**, nicht als kostenlos interpretieren. Optionale Positionen separat ausweisen.
5. **Technische Prüfung:** Beim Fertigstellen der Komponentenliste Kosten- und Plausibilitätsprüfung dokumentieren; tatsächlichen Benutzer/Zeitpunkt und Revisionsstand festhalten. Warnung bei gestiegenem EK; bei Überschreiten eines konfigurierbaren Schwellenwerts zusätzliche kaufmännische Kenntnisnahme/Freigabe. Technische Freigabe darf die Angebotskalkulation nicht rückwirkend ändern.
6. **Einkaufsübergabe:** Erst nach freigegebener technischer Stückliste folgt die Prüfung tatsächlicher Odoo-Lagerbestände/Reservierungen/offener Bestellungen und die **Fehlmengen**-Disposition. Die Artikelampel (Grün/Gelb/Rot) wird sowohl in der Artikelliste als auch bei Auswahl und Bestellung gezeigt und in einem separaten, serverseitig verbindlichen Bestellfreigabeworkflow durchgesetzt. Verpackungseinheiten und Mindestbestellmengen sind zunächst Hinweise.
7. **Nachänderungen:** Technische Änderung nach Übergabe löst eine neue kontrollierte Revision mit erneutem Delta/technischer Prüfung aus; bereits gebuchte Bestellungen, Lieferungen, Rechnung und Lagerbewegungen bleiben unverändert und müssen durch separate Odoo-Prozesse behandelt werden.

## Beispiel (rein illustrativ)

| Artikel | kalkulierter EK | tatsächlich gewählt | Differenz |
| --- | ---: | ---: | ---: |
| Leistungsschalter | 850 EUR | 990 EUR | +140 EUR |
| Sicherungslasttrenner | 420 EUR | 350 EUR | -70 EUR |
| Schütz | 180 EUR | 240 EUR | +60 EUR |
| Reihenklemmen | 150 EUR | 130 EUR | -20 EUR |
| Gesamt | 1.600 EUR | 1.710 EUR | +110 EUR (6,875 %) |

Die Delta-Anzeige wird beim Bearbeiten aktualisiert und muss Mengen, Einheit, Währung und Preisgültigkeit prüfen. Die Differenz ist **interne EK-Abweichung**, keine automatische Kunden-Nachtragsforderung.

## Abgleich mit Code am 07.12.2026

**Bereits vorhanden:** Baseline-Snapshot, kalkulierter/aktueller Material-EK, Delta EUR/Prozent, Nullpreiswarnung, Materialrevisionen, Schrank-/LV-Zuordnung, Änderungsprotokoll und Wizard (`sab_bom_material_control.py`, `sab_bom_material_wizards.py`).

**Wesentliche Lücke:** Der derzeitige Materialänderungswizard ist ausschließlich für **Einkaufsberechtigte** freigegeben (`_purchaser`); diese Rolle entspricht nicht dem hier geforderten primären technischen Ersteller. Der Wizard vergleicht außerdem bereits eine vorliegende Materialliste, während der technische Detailauswahl-Prozess zeitlich **vor** der ersten verbindlichen Einkaufsfreigabe durchlaufen werden muss.

**Implementierungs-/Abnahmekriterien:**
- Einen technisch berechtigten Auswahl- und Austausch-Workflow vor der ersten Einkaufsübergabe bereitstellen (mit eindeutigem Rollen-/Berechtigungsmodell; kein pauschales `sudo()`).
- Positionsebene: Altprodukt, Neu-/Alternativprodukt, Menge, EK, Differenz, Bemerkung.
- Schrankebene/Projektebene: Summen und sofort sichtbare Delta-EUR/%.
- Vor Abschluss: Pflichtangaben, unbepreiste Artikel und nicht kompatible Alternativen sperren oder ausdrücklich zur Prüfung stellen.
- Gespeicherter technischer Prüfstand ist revisionsfähig und unveränderlich; historischer Kunden-VK bleibt fix.
- Erst nach Odoo.sh-Integrationstests und praktischer Freigabe in den Einkauf übernehmen.

**Status:** Fachliche Anforderung dokumentiert; dieser Commit ist Dokumentation und keine Behauptung, dass der neue technische Auswahlprozess bereits implementiert ist.
