# Materialmatrix: sauberer Excel-Export und lesbare Druckeinstellungen – 13.12.2026

Ausgang: d488a27af56d5a37bcae4ef18042dd29758f9403, Version 19.0.5.178.77.
Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand. Keine historischen Daten, keine Produktivdaten, kein Merge.

## Operative Korrektur

Der bestehende XLSX-Export übernimmt den HTML-Text der Artikelzelle. Seit der technischen Sammelbearbeitung steht darin zusätzlich ein Link auf technical-all. Im Export ergab das reproduzierbar „MaterialTechnik: alle bearbeitbaren Zuordnungen“ statt „Material“. Nur der zusätzliche technische Sammelaktionslink in der Artikelspalte wird beim Parsen des Exportes entfernt. Tatsächlicher Artikeltext, übrige Links als Text, Bemerkungen, führende Nullen der Artikelnummer, Mengen und Kosten bleiben erhalten; kein Eingriff in die HTML-Arbeitsmaske, Freigaben, Rechte oder Daten.

Die Materialseite einer dynamischen Matrix wurde bisher immer auf eine A4-Seitenbreite skaliert, unabhängig von der Anzahl der Verteiler. Sie erhält jetzt normale Druckskalierung (100 %, bei XLSX impliziter Standard), horizontale Seitenfolge, wiederholte Spalten Pos./Artikel und wiederholte Überschriften. Das schmale Verteiler-EK-Blatt behält seine bisherige Breitenanpassung. Dies ist eine Druckeinstellung der Arbeitsmappe, kein Nachweis eines realen Druckertreibers oder Odoo-PDFs.

## Tatsächliche Prüfungen

- Vollständige lokale Kopie der beiden betroffenen Python-Dateien aus der Ausgangs-SHA anhand Git-Blob-SHA geprüft. Zwei neue echte XLSX-Regressionsfälle mit openpyxl scheitern auf dem Ausgangsstand und bestehen auf dem Kandidaten. Alle sechs Tests der Exporttestklasse bestehen; Syntaxprüfung beider Dateien erfolgreich. Exportmodell-Blob 6b820303096d7c10af4809ecd37256d7a3a30e95 und Test-Blob 040d1eb2396591d50c351c5a67392af6966b9fa2 entsprechen exakt dem lokal geprüften Stand. Keine vollständige lokale Odoo-Laufzeit.
- Drei in GitHub übersprungene vorhandene Chromium-Layouttests der Ausgangs-SHA lokal tatsächlich ausgeführt (TestFormChatterBrowser und TestOverviewBrowser, exakte Git-Blobs der beiden Testdateien und CSS-Dateien). Alle drei bestanden. Zusätzliche isolierte Browserprobe mit 28 Spalten der Matrix bei 1600, 900 und 500 px: horizontales Scrollen innerhalb der Matrix; bei Desktopbreiten Pos. und Artikel lückenlos fixiert, bei 500 px nicht fixiert. Keine Live-Odoo-GUI oder Rollenabnahme.
- Ausgangs-SHA: GitHub Schnelltests 49149726272 und Community 49149726275 erfolgreich. Gelesene Jobs 151193607737, 151193607482, 151193607748: 1004 Python-Tests, 3 übersprungen (1001 bestanden), 76 JS-Prüfungen, 347 native Odoo-Tests, 5 PostgreSQL-Paralleltests, 2 Mindestbestandsproben. Gesonderte native Aggregationsprobe weiterhin 1 Fehler: 7 statt 3 native Bestellpositionen. Kein vollständiger Abnahmenachweis. Kandidaten-CI separat prüfen.
- Browsersteuerung: Chromium gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Direkter Git/Curl-Zugang ohne DNS-Auflösung; authentifizierte GitHub-Schnittstelle funktioniert. Keine aktuelle Odoo.sh-Build-ID, keine Installations-/Serverprotokolle, keine produktiven Zugriffe.

## Weiterhin offen

Native Bestellaggregation bleibt der wesentliche strukturelle Engpass. In sab_odoo_purchase_bridge_runtime.py wird je Materialanforderung eine Command.create-Bestellzeile erzeugt; sab_odoo_purchase_bridge.py zählt Materialpositionen über diese singuläre Zuordnung, verknüpft/entkoppelt einzelne Anforderungen; sab_odoo_stock_bridge.py überträgt die singuläre Zuordnung auf Lagerbewegungen und hält diese bei Split/Merge auseinander. Eine reine Gruppierung der Command.create-Einträge würde daher Mengenallokationen, Storno und Empfangsfortschritt gefährden. Die getrennte native Aggregationsprobe bleibt unverändert offen. Nächster operativer Schritt ist die gemeinsame, nachvollziehbare Mengenallokation je echter Bestellposition einschließlich Lagerbewegungsaufteilung und Nettoempfang je Bedarf. Keine unsichere Änderung an bestehenden bestätigten Bestellungen. Weitere offene Punkte: revisionsübergreifende Abrechnung, Kundenlieferscheine und Gesamtabnahme.
