# 19.0.5.178.74 – Technische Sammelentfernung und Kostenvorschau

13.12.2026, ausschließlich agent/leitfaden-gesamtstand. Ausgang dce65ac9a9444b5c4dd7bf502c336639d4b7f4fa, 19.0.5.178.73.

## Ausgangsnachweis
GitHub-Actions 49124440764 und 49124440778 erfolgreich; gelesene Jobs 151112884102, 151112883923, 151112884860: 975/978 Python (3 übersprungen), 75 JS, 345 native Odoo-Tests (einschließlich der neuen Sammelaustauschregression), fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben. Die getrennte Aggregationsprobe ist nachweislich weiter fehlgeschlagen (7 statt 3 echte Bestellzeilen). Kein Odoo.sh-Nachweis.

## Funktion
Auftrag/Projekt → Gesamtmaterialmatrix → Technik: alle bearbeitbaren Zuordnungen dieses Artikels → explizite Zeilenauswahl → Ausgewählte Zuordnungen entfernen. Bestehender nativer Dialog mit unveränderlicher Aktion und Ausgangsauswahl, Bestätigung und Pflichtgrund. Server prüft Rolle, normalen Schreib-/Löschzugriff, exakte unveränderte Auswahl, noch nicht übergebene technische Entwürfe desselben Auftrags und Artikelidentität unter bestehenden Sperren. Normales unlink, bestehender transaktionaler technischer Audit je Schrank. Keine Änderungen an freigegebenen/historischen Positionen oder eingefrorener Angebotsbasis. Eine leere Stückliste bleibt nicht freigabefähig. Einzelpositionsbearbeitung und bestehender Austausch bleiben erhalten.

Der gemeinsame Dialog zeigt aktuelle ausgewählte Menge, optionalen Status, vorherigen und neuen Netto-EK und Differenz für die Auswahl. Fehlende/Nullpreise werden als unbekannt behandelt; bei Entfernung ist der neue Wert null, aber keine belastbare Differenz bei unbekanntem altem EK. Beim Austausch wird der eingegebene geprüfte neue EK verwendet. Es ist keine Projekt-/Angebotsdelta-Vorschau: diese Vergleiche bleiben in der Gesamtmaterialmatrix nach der Speicherung.

## Prüfung und Grenzen
Chromium/Playwright startete tatsächlich; Odoo.sh ERR_BLOCKED_BY_ADMINISTRATOR, kein authentifizierter Build-/Logzugriff. Direkte DNS-Auflösung zu GitHub und Odoo.sh fehlgeschlagen, GitHub-Connector verfügbar; keine lokale Odoo-/PostgreSQL-Runtime. Isolierter Kandidat auf festem SHA mit unveränderter Remote-Basis. Lokale Syntaxprüfung der neuen Methodenkörper und 12 isolierte Prüfungen erfolgreich (Ersatzobjekte, keine Odoo-Laufzeit). Native Regression prüft UV1/UV3 entfernen, UV2 unverändert, Kosten 180→60, eingefrorene Angebotsbasis, Audit, stale Auswahl, Rollen, Pflichtgrund/Bestätigung, Wiederholung und Sperre leerer Stücklisten. Neue native CI, GUI-Vorschau/Onchange und Odoo.sh noch nicht bestätigt. Keine historische Änderung, kein Produktivzugriff. Bestellaggregation und revisionsübergreifende Abrechnung bleiben offen.
