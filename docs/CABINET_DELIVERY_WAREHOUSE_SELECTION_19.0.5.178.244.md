# Auslieferungslager im Kundenlieferschein – 21.12.2026

Ausgang: `4df88539ab2b18c587dbd80b7b09e28ded4a5ff7`, Modul 19.0.5.178.243. Arbeitsbranch ausschließlich `agent/leitfaden-gesamtstand`.

## Befund und Korrektur

Der bestehende native Lieferentwurfsdialog verlangt eine einstufige direkte
Auslieferung aus dem firmeneigenen Lager. Die bisherige Auswahl zeigte dagegen
alle ausgehenden Vorgangsarten der Firma und blieb auch bei genau einer
zulässigen Vorgangsart leer. Eine falsche Auswahl wurde erst beim Erstellen
des Entwurfs abgewiesen.

Der Projekt-/Auftragseinstieg und der Auftragswechsel wählen jetzt genau dann
automatisch vor, wenn genau eine passende und für den Benutzer lesbare
Vorgangsart existiert. Mehrere zulässige Vorgangsarten bleiben eine bewusste
Auswahl. Neu laden bewahrt die gültige Auswahl, löscht aber eine inzwischen
ungültige Auswahl, statt still das Lager zu wechseln. Die Ansicht zeigt nur
zulässige Vorgangsarten und erklärt die fehlende Lagerkonfiguration. Die
Fertigproduktauswahl filtert zusätzlich die vom bestehenden Servercheck
ausgeschlossenen Gehäuse, nicht lagerfähigen, inaktiven und verfolgten
Produkte. Einheiten- und Materialausschlüsse werden weiterhin bei der
Entwurfserstellung verbindlich geprüft.

Die Serverprüfung der tatsächlichen Erstellung verwendet dieselbe
Lagerprädikatsfunktion einschließlich Quelllagerfirma und internem Standort.
Keine Änderung an Mengen, Fertigstellungsfreigabe, Reservierung, tatsächlicher
Auslieferung, Kundenversand, Historie oder PDF.

## Nachweise und Grenzen

Ausgangs-SHA: [Schnelltests 50814571674](https://github.com/spreyer-prog/sab-p/actions/runs/50814571674)
und [Community 50814571648](https://github.com/spreyer-prog/sab-p/actions/runs/50814571648)
completed/success. Gelesene Joblogs: 2024 Python-Tests, JS erfolgreich,
444 reguläre native Tests (0 failed, 0 errors), 8 PostgreSQL-Tests,
4 reale ORM-Parallelfälle, 2 Mindestbestandsproben PASS, Matrix-GUI mit
Mengenänderung, Einkauf, Lieferantenauswahl, Austausch und Mehrfachergänzung PASS.
Separate Diagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3, KNOWN_FAIL_2_INSTEAD_OF_1
und KNOWN_FAIL_MIXED_2_INSTEAD_OF_1; keine Aggregationsabnahme.

13 isolierte lokale Regressionen der drei neuen Funktions-/Methodenkörper
mit synthetischen Testdoppeln bestanden; Syntax dieser Kandidatenfragmente
und der isolierten Testdatei bestanden. Vorhandene native Regression
TestCabinetFirstBom.test_native_cabinet_delivery_draft_selection_partial_and_cancel
um gültige Vorgangsart, eindeutige Vorauswahl, Neuladen und serverseitige
Ablehnung einer eingehenden Vorgangsart ohne Erzeugung eines Picking erweitert.
Native Kandidaten-CI und tatsächliche GUI-/Enterprise-Abnahme separat offen.
Kein vollständiger lokaler Checkout oder Odoo-/PostgreSQL-Runtime verfügbar.

GitHub lesbar; direkter Git/DNS nicht verfügbar. Chromium 144.0.7559.96
startete tatsächlich, Navigation zum bekannten Odoo.sh-Entwicklungsbranch
scheiterte mit ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung,
Build-ID, Installations- oder Serverprotokolle gelesen. Frühere
Parallel-Automation vom Nutzer als gestoppt angegeben; externe
Arbeitsverzeichnisse nicht einsehbar, Automationsabfrage HTTP 404. Offener
Odoo.sh-PR #1 bleibt unangetastet. Keine Datenänderung in Odoo.

## Nächster Schritt

Operative native Mehrfachallokation ist weiterhin der zentrale offene
Geschäftsprozess. Die aktuelle Datenstruktur erzwingt eine Quelle pro
Bestellposition; reines Zusammenfassen der Bestellzeilen würde die Zuordnung
der Bewegungen, die Bedarfsanzeige und den Rechnungsabgleich beschädigen.
Dieses unabhängige Lieferpaket ersetzt diesen Umbau nicht.
