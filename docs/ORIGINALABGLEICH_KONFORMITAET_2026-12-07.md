# Originalabgleich Konformität / Prüfprotokoll – 07.12.2026

**Quellen:** In ChatGPT Library wiedergefundene sechsseitige `Konformitätserklärung.pdf` (Beispiel A26.0303 / des-tec GmbH / Mc Donalds, 20.08.2026) und `SAB-P_Druckvorlagen_Pruefbericht.pdf`. Im Repository: `report/sab_production_document_report_conformity.xml`, `views/sab_production_document_views.xml`.

## Seitenvertrag
1. Deckblatt / Übersicht (SP_PRF-DBL_D1)
2. Prüfprotokoll mit 25 einzelnen Prüfpositionen 1.0–1.7, 2.0–2.3, 3.0–3.4, 4.0–4.3, 5.0, 6.0–6.2 (SP_PRF-PR_D1)
3. Erklärung des Herstellers (SP_PRF-HE_D1)
4. DGUV Vorschrift 3 (SP_PRF-DGUV_D1)
5. EMV-Richtlinie (SP_PRF-EMV_D1)
6. Niederspannungsrichtlinie (SP_PRF-NSR_D1)

Alle sechs Seiten im Original A4 hoch. Die vorhandene QWeb-Vorlage enthält bereits diese sechs Seiten und die Tabelle. Die automatisierten Strukturtests ersetzen **keinen** visuellen 1:1-PDF-Vergleich.

## Nachgewiesene Lücke und kleine Korrektur

Die Konformitätsseiten verwenden `doc.inspector_name` und `doc.inspection_date`. Im Formulardatensatz waren diese Felder nur in einer Gruppe sichtbar, die bei Dokumentart `conformity` ausgeblendet war. Die Eingabe beider Felder ist nun als eigene gemeinsame Gruppe für Konformität und Prüf-/Infoschilder zugänglich. Die Messdatenfelder bleiben bei ihren eigentlichen Prüf-Dokumentarten. Es wird kein vorhandener Wert überschrieben und keine Prüfentscheidung erfunden.

## Nächste fachliche Arbeiten

- **Prüfpositionen:** Die Original-PDF enthält Einzelresultate `iO`, `niO`, `nr` und Bemerkungen. Die QWeb-Seite 2 hat derzeit leere Ergebnis-/Bemerkungszellen. Für eine verbindliche Konformitätsausgabe fehlen noch strukturierte je-Schrank-Prüfzeilen, Validierung, Protokollversionierung und die gezielte Übernahme in die Ausgabe. Die Musterwerte aus dem Original dürfen **nicht** als aktuelle Prüfergebnisse kopiert werden.
- **Normwahl PSC/DBO:** Der Bericht zeigt beide Auswahlkästchen als unbelegte Rahmen. Für das aktuelle Produkt ist eine fachlich bestätigte Normteil-/Produktauswahl statt einer stillschweigenden Festlegung nötig.
- **Abschluss/Freigabe:** Aktuelle Pflichtfeldprüfung vor Fertigstellung/Druck sowie revisionssichere Snapshots müssen auf einem realen Prüfschrank nachgewiesen werden.
- **Layout:** Seite 2 mit Original-Sichtprüfung, Mechanik, Elektrik, Schutz und Endkontrolle visuell vergleichen; Seitenumbrüche und auf Originalpapierformat gerenderte PDFs testen.

**Status:** In diesem Schritt nur Eingabeoberfläche, Odoo-Regressionstest und isolierter 6-Seiten-/25-Punkte-Vertrag ergänzt; vollständige Odoo.sh-Integration für den neuen Commit noch offen. `main` und Produktivdaten bleiben unangetastet.
