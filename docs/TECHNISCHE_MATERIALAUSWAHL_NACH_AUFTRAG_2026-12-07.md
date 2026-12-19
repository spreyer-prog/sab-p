# Verbindlicher Sollprozess – Technische Materialauswahl nach Auftrag

Stand 07.12.2026. Ergänzung zum `docs/LEITFADEN_GESAMTSTAND.md`, fachliche Präzisierung der Phasen A–D.

## Aktueller Implementierungsstand

Das gebündelte Entwicklungspaket **19.0.5.118.0** setzt die unten zuletzt festgelegte Reihenfolge ohne pauschale Rückfreigabe um und erweitert die Kostenbezüge, Änderungsprotokolle und Disposition. Details und verbleibende Laufzeitabnahme stehen in [MATERIAL_WORKFLOW_19.0.5.118.0.md](MATERIAL_WORKFLOW_19.0.5.118.0.md). Die technischen Entwurfsstücklisten waren bereits vorher bearbeitbar; der einkaufsgebundene Wizard ist der nachgelagerte Bearbeitungsschritt. Er muss nicht pauschal für die Technik geöffnet werden.

Die als „Abgleich mit Code“ und „noch zu implementieren“ formulierten Befunde weiter unten beschreiben den historischen Stand vor diesem Paket. Sie sind keine erneute Aufgabenliste für bereits vorhandenen Code. Der aktuelle Stand ist noch nicht durch ein vollständiges Odoo.sh-Upgrade und Odoo-Transaktionstests abgenommen.

## Grundprinzip

Eine beauftragte Angebotskalkulation erzeugt **nur eine unverbindliche technische Materialvorschlagsliste**. Das kalkulierte Material ist die **unveränderliche wirtschaftliche Referenz**; es darf ohne technischen Abgleich nicht automatisch zur tatsächlichen Lieferantenbestellung werden.

## Rollen und Reihenfolge

1. **Auftrag erhalten:** Angebot mit Artikeln, Bauteilen, Mengen, kalkulierten EK, Hilfsmaterial und Preis-Snapshots einfrieren. Bestehende Angebotswerte, LV-/NTG-Zuordnungen und Kundenpreise nicht umschreiben.
2. **Technische Vorschlagsliste:** Pro physischem Schrank bzw. Verteiler den kalkulierten Materialvorschlag mit seiner Herkunft (Angebotsposition, Kalkulationsartikel, LV/NTG) erzeugen; noch **keine** verbindliche Freigabe und **keine** Lieferantenbestellung.
3. **Technische Detailauswahl:** Ein berechtigter technischer Benutzer wählt die tatsächlich erforderlichen Odoo-Produkte / Lieferantenartikel aus; kann Positionen ersetzen, hinzufügen, entfernen und Mengen gezielt verändern. Technische Eigenschaften und Austauschbegründungen optional, für sicherheitsrelevante Substitutionen verpflichtend. Keine automatische Mengenzuordnung anhand von Texttreffern; jeder Schrank/Verteiler und jede LV-Position bleibt zugeordnet.
4. **Live-EK-Vergleich:** Gegen die fixierte Angebots-Ausgangsbasis kalkulierten Material-EK, aktuellen technischen EK, absolute und relative Differenz kontinuierlich berechnen – für **jede Position**, **jeden Schrank**, **gesamtes Projekt**. Zusätzliche/entfallene Positionen explizit mit EK 0 auf der fehlenden Seite zeigen; fehlende Stammdaten-EK als **ungeklärt**, nicht als kostenlos interpretieren. Optionale Positionen separat ausweisen.
5. **Technische Prüfung:** Beim Fertigstellen der Komponentenliste Kosten- und Plausibilitätsprüfung dokumentieren; tatsächlichen Benutzer/Zeitpunkt und Revisionsstand festhalten. Warnung bei gestiegenem EK; bei Überschreiten eines konfigurierbaren Schwellenwerts zusätzliche kaufmännische Kenntnisnahme/Freigabe. Technische Freigabe darf die Angebotskalkulation nicht rückwirkend ändern.
6. **Einkaufsübergabe:** Erst nach freigegebener technischer Stückliste folgt die Prüfung tatsächlicher Odoo-Lagerbestände/Reservierungen/offener Bestellungen und die **Fehlmengen**-Disposition. Die Artikelampel (Grün/Gelb/Rot) wird sowohl in der Artikelliste als auch bei Auswahl und Bestellung gezeigt und in einem separaten, serverseitig verbindlichen Bestellfreigabeworkflow durchgesetzt. Verpackungseinheiten und Mindestbestellmengen sind zunächst Hinweise.
7. **Nachänderungen:** Einkaufsänderungen nach der einmaligen Technikfreigabe bleiben im Einkaufsschritt erlaubt, lösen eine nachverfolgbare Materialrevision und einen aktualisierten EK-Vergleich aus, aber **keine generelle erneute Technikfreigabe**. Bereits gebuchte Bestellungen, Lieferungen, Rechnungen und Lagerbewegungen bleiben unverändert und werden ausschließlich über die hierfür vorgesehenen separaten Odoo-Prozesse korrigiert.

## Beispiel (rein illustrativ)

| Artikel | kalkulierter EK | tatsächlich gewählt | Differenz |
| --- | ---: | ---: | ---: |
| Leistungsschalter | 850 EUR | 990 EUR | +140 EUR |
| Sicherungslasttrenner | 420 EUR | 350 EUR | -70 EUR |
| Schütz | 180 EUR | 240 EUR | +60 EUR |
| Reihenklemmen | 150 EUR | 130 EUR | -20 EUR |
| Gesamt | 1.600 EUR | 1.710 EUR | +110 EUR (6,875 %) |

Die Delta-Anzeige wird beim Bearbeiten aktualisiert und muss Mengen, Einheit, Währung und Preisgültigkeit prüfen. Die Differenz ist **interne EK-Abweichung**, keine automatische Kunden-Nachtragsforderung.

## Historischer Abgleich vor Entwicklungspaket 19.0.5.118.0

**Bereits vorhanden:** Baseline-Snapshot, kalkulierter/aktueller Material-EK, Delta EUR/Prozent, Nullpreiswarnung, Materialrevisionen, Schrank-/LV-Zuordnung, Änderungsprotokoll und Wizard (`sab_bom_material_control.py`, `sab_bom_material_wizards.py`).

**Damals erkannte Lücke:** Der Materialänderungswizard ist ausschließlich für **Einkaufsberechtigte** freigegeben (`_purchaser`). Die technische Bearbeitung erfolgt bereits an der vorgelagerten Entwurfsstückliste. Zu ergänzen waren durchgehende Positionsvergleiche, feste Technikreferenzen und der endgültig abgestimmte Einkaufsablauf; eine bloße Öffnung des Einkaufswizards für Technikrollen hätte diese Lücken nicht geschlossen.

**Implementierungs-/Abnahmekriterien:**
- Einen technisch berechtigten Auswahl- und Austausch-Workflow vor der ersten Einkaufsübergabe bereitstellen (mit eindeutigem Rollen-/Berechtigungsmodell; kein pauschales `sudo()`).
- Positionsebene: Altprodukt, Neu-/Alternativprodukt, Menge, EK, Differenz, Bemerkung.
- Schrankebene/Projektebene: Summen und sofort sichtbare Delta-EUR/%.
- Vor Abschluss: Pflichtangaben, unbepreiste Artikel und nicht kompatible Alternativen sperren oder ausdrücklich zur Prüfung stellen.
- Gespeicherter technischer Prüfstand ist revisionsfähig und unveränderlich; historischer Kunden-VK bleibt fix.
- Erst nach Odoo.sh-Integrationstests und praktischer Freigabe in den Einkauf übernehmen.

**Status:** Fachliche Anforderung dokumentiert; dieser Commit ist Dokumentation und keine Behauptung, dass der neue technische Auswahlprozess bereits implementiert ist.

## Verbindliche Präzisierung: Technik UND Einkauf dürfen Material ändern (07.12.2026)

**Die Liste aus der Angebotskalkulation ist ausschließlich ein Vorschlag.** Die nachgelagerten Änderungen sind ausdrücklich in **beiden** Zuständigkeitsbereichen erlaubt und in jedem Bearbeitungsstadium live mit der ursprünglichen, unveränderlichen Angebots-EK-Basis zu vergleichen.

### Stufe 1 – Technik wählt tatsächliche Komponenten

- Nach „Auftrag erhalten“ erzeugt die Suite den Vorschlag aus dem beauftragten Angebot je Verteiler / Schrank.
- Die Technik darf Produkt, Fabrikat, Lieferantenartikel, Alternativkomponente, Menge und Zuordnung individuell anpassen; Komponenten hinzufügen und entfallen lassen.
- Schon **vor dem Speichern** zeigt die Auswahl zu jedem betroffenen Artikel: kalkuliertes Originalprodukt/-menge/-EK, technisch gewählte Komponente/-menge/-EK und die Differenz in EUR und Prozent. Bei Austausch ist die zu ersetzende Altposition eindeutig zu referenzieren.
- Zusätzlich immer Summen je Schrank/Verteiler und Gesamtprojekt, inklusive aller seit Angebotsannahme erfolgten Änderungen, anzeigen.
- Die Technik prüft die technische Eignung, begründet kritische Änderungen und gibt die vollständige Materialliste an den Einkauf frei. Die ursprüngliche Angebotskalkulation bleibt unverändert.

### Stufe 2 – Einkauf darf erneut Komponenten austauschen

- Der Einkauf erhält **die tatsächlich durch die Technik freigegebene Liste**, nicht nur das alte Angebotsmaterial.
- Er darf die Mengen und Artikel erneut ändern, insbesondere technisch geeignete Alternativen oder vorhandene Lagerartikel wählen, Artikel streichen oder zusätzliche Positionen aufnehmen. Die Auswirkung auf Reservierungen und tatsächliche Bestellfehlmengen wird separat ausgewiesen.
- **Auch im Einkaufs-Änderungsdialog vor dem Speichern** steht für jede Änderung der ursprüngliche Angebots-EK neben dem aktuellen Gesamt-EK; Ergänzungen und Streichungen werden als echte Mehr-/Minderkosten geführt. Der Einkauf sieht zusätzlich die Zwischenabweichung zu der zuletzt technisch freigegebenen Liste, damit nachvollziehbar bleibt, **wer** die Mehrkosten verursacht hat.
- Bei Auswahl eines verfügbaren Lagerartikels sind der relevante interne Bewertungs-/Kostensatz, der Angebotssnapshot und der bei einer echten Neubeschaffung gültige Lieferanten-EK unterscheidbar. Ein Lagerartikel ist nicht kostenfrei. Einsparungen aus vermiedenen Käufen und EK-Veränderungen dürfen nicht doppelt gezählt werden.
- **Keine obligatorische zweite Technikfreigabe nach Einkaufsänderungen.** Der Einkauf ist berechtigt, die von der Technik freigegebene Liste innerhalb seines eigenen Bearbeitungsschritts zu optimieren und anschließend zur Bestellung weiterzugeben. Die Änderungen werden lückenlos mit Alt-/Neuartikel, Menge, EK, Differenz und Bearbeiter protokolliert. Fachliche Eignungs- und Freigabeprüfungen, die für einzelne Artikel oder geltende Sicherheitsanforderungen erforderlich sind, bleiben davon unberührt; daraus entsteht aber keine generelle erneute Freigabestufe durch die Technik.
- Nach der **einmaligen Freigabe durch die Technik** nimmt der Einkauf seine Änderungen vor, ermittelt Lagerverfügbarkeit und Fehlmengen und führt die finalen Bestellpositionen in echte `purchase.order` über. Die Artikelampel wird beim Artikelwählen und Bestellen angezeigt und nach den gesonderten Artikel-Freigaberegeln serverseitig durchgesetzt.

### Sichtbarer Kostenvergleich in beiden Dialogen

Für **jede** Änderung und die daraus entstehende Gesamtansicht sind mindestens erforderlich:

| Vergleichssicht | Spalte/Inhalt |
| --- | --- |
| Angebotsbasis | Originalartikel, Ursprungsmenge, ursprünglicher kalkulierter Netto-EK und Gesamt-EK |
| Technischer Stand | Nach Technikfreigabe gewählter Artikel, Menge, EK, Kostenabweichung zum Angebot |
| Aktueller Einkaufsstand | Jetzt ausgewählter Artikel, Menge, Lieferanten-/Lager-EK und Gesamt-EK |
| Beide Deltas | Einkaufsänderung gegenüber Technikstand **und** kumulierte Abweichung gegenüber Angebot, EUR und Prozent |
| Verantwortlichkeit | Bearbeiter (Technik/Einkauf), Zeitstempel, Begründung, Revision; keine pauschale zweite technische Freigabe |

*Beispiel:* Ursprünglicher Schalter 800 EUR; Technik wählt Schalter A für 920 EUR (Technik +120 EUR); Einkauf wählt technisch gleichwertigen Lager-/Alternativschalter B zu bewertetem EK 860 EUR (Einkauf -60 EUR gegen Technik, **gesamt +60 EUR gegenüber Angebot**). Ein Teil darf niemals als „-60 EUR gegenüber Angebot“ erscheinen.

**Nicht als umgesetzt ausgeben:** Aktuell gibt es bereits Baseline-, Summen- und Änderungswizard-Komponenten, der Wizard ist aber einkaufsrollengebunden. Die vollständig abgestimmte zweistufige Bearbeitung **ohne automatische Rückfreigabe durch die Technik** und die explizite Darstellung beider Deltas sind noch zu implementieren und in Odoo.sh zu testen.

## Letzte verbindliche Prozessentscheidung (07.12.2026)

**Angebot → Technik bearbeitet und gibt frei → Einkauf bearbeitet und optimiert → Bestellung.**

Diese vom Auftraggeber ausdrücklich bestätigte vierstufige Reihenfolge hat Vorrang vor früheren Formulierungen in diesem Dokument, insbesondere vor Forderungen nach einer pauschalen zweiten Technikfreigabe. Beide Bearbeitungsstufen sehen sofort die EK-Abweichung zum unveränderlichen Angebotsstand; der Einkauf sieht zusätzlich seine Differenz gegenüber dem freigegebenen Technikstand. Eine einzelne Artikel-Ampelfreigabe ist davon getrennt und nicht mit einer zweiten Technikfreigabe gleichzusetzen. Keine Änderung von Angeboten, historischen Dokumenten oder bereits gebuchten Lager-/Bestellvorgängen.
