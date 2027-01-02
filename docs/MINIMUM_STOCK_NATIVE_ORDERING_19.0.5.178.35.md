# Native gemeinsame Mindestbestandsauffüllung – 19.0.5.178.35

Stand: 12.12.2026. Ausgangscommit 36478665e5c8ac82cc11d01cc6179226fd195556. Nur Entwicklungsbranch.

## Operativer Teilumfang

Der bisherige Bestellerzeugungspfad übernahm den je Bedarf berechneten vollständigen Mindestbestandszuschlag. Jetzt wird vor Erzeugung nativer Bestellpositionen der bestehende gemeinsame Planer im tatsächlichen Aufrufpfad verwendet. Im eindeutig belegten direkten Ein-Lager-Fall ohne Lagerhistorie erhält höchstens ein ausgewählter automatischer Bedarf den gemeinsamen Auffüllrest. Beispiel: UV-Bedarfe 6 und 4, Mindestbestand 5, gemeinsam 11+4 statt 11+9. Bereits angelegte native RFQs und vollständig offene direkte bestätigte Zugänge werden als bedingte Versorgung berücksichtigt, nicht als verfügbarer Bestand. Storno zählt nicht. Manuelle Bestellmengen bleiben unverändert. Angebots- und Technik-EK werden nicht verändert. Keine Bestellaggregation in diesem Paket.

Bestehende Adapter für Quants, RFQs und bestätigte native Eingangshistorie werden genutzt. Die Erzeugung bindet bei automatischer Auffüllung den tatsächlich geprüften Eingangsvorgang. Unternehmens-/Produkt-Transaktionssperre wird im unterstützten nativen Erzeugungspfad vor Planung und Erstellung erworben. Vollständige Konkurrenzprüfung mit anderen Odoo- und Legacy-Schreibpfaden fehlt noch.

## Grenzen / sichere Teilimplementierung

Automatische Auffüllung bei vorhandenem physischem Bestand, Reservierungen, SAB-P-Lagerhistorie, nicht abgeglichener Altbestellung, Teilwareneingang, Retoure oder mehrdeutigem Lagerweg wird bewusst mit verständlicher Fehlermeldung abgewiesen, statt nicht belegte Mengen zu bestellen. Explizite manuelle Bestellmenge bleibt im unterstützten Zugriff möglich. Keine Umschreibung von Altbestellungen, Lagerbewegungen oder Kostensnapshots. Vorschau-/Dialogwerte sind weiterhin noch nicht gemeinsam disponiert; Korrektur erfolgt vor der tatsächlichen Bestellerzeugung. Vollständige Integration der Bestands-/Reservierungs-/Retourenhistorie und GUI-Nachweis sind offen. Kein vollständiger Abnahmenachweis.

## Tests

Lokal: 10 isolierte Tests des neuen Rechenpfades mit bestehendem Planer erfolgreich; Syntaxprüfung des neuen Modells und der isolierten Testdatei erfolgreich. Kein lokaler ORM-/PostgreSQL-Test möglich. Die bisherigen beiden strikten nativen Sollproben (Batch/aufeinanderfolgende RFQs) bleiben unverändert. Vier zusätzliche native Testfälle für manuelle Menge, bestätigte offene Bestellung, Storno und sichere Ablehnung der nicht abgeglichenen Lagerhistorie sind ergänzt und noch auszuführen. Die nativen CI-Ergebnisse des neuen Commits sind noch offen. Ausgangscommit: GitHub Schnelltest und Community-Workflow success laut live abgefragten Run-Metadaten; Logs nicht erneut gelesen.

Odoo.sh: DNS nicht verfügbar, gestarteter Chromium mit ERR_BLOCKED_BY_ADMINISTRATOR beim Entwicklungsbranch. Keine authentifizierte Sitzung, Build-ID, Logs oder GUI-Abnahme nachgewiesen. Keine Produktivdaten verwendet.

## Nächster Schritt

Neue native CI und strikte Mindestbestandsproben auswerten, danach Bestands-/Teilwareneingangs-/Retourenabgleich und Transaktionsschutz weiterer Schreibpfade integrieren. Native Bestellaggregation mit mengenbezogenen Mehrfachallokationen bleibt separat offen.
