# 16.12.2026 – Projektübergreifende Aggregationsabnahme (Testpaket, Modul 19.0.5.178.141)

Ausgangs-SHA: `ca2b2d05a153a13f31a0b24a80678aec38a9c650`. Ausschließlich agent/leitfaden-gesamtstand, unveränderte Modulversion, keine Modell- oder historischen Datenänderungen.

## Tatsächlicher Ausgangsnachweis

- Schnelltests [49779659290](https://github.com/spreyer-prog/sab-p/actions/runs/49779659290) completed/success, gelesener Python-Job 153359291431: 1407 Tests insgesamt, 6 übersprungen; JavaScript-Job 153359292125 success.
- Community [49779659192](https://github.com/spreyer-prog/sab-p/actions/runs/49779659192) completed/success, gelesener Job 153359291419: 385 native Tests ohne Fehler, 5 PostgreSQL-Tests, zwei Mindestbestandsproben PASS. Die separate 7→3-Probe enthält den Lifecycle-Marker und endet weiterhin ausdrücklich KNOWN_FAIL_7_INSTEAD_OF_3.
- GitHub-API verfügbar; direkter Git-Zugang/DNS für github.com und www.odoo.sh fehlgeschlagen. Chromium tatsächlich gestartet, nach 15 Sekunden kein DOM (zusätzlich EGL-Initialisierungsfehler). Kein lokales Odoo/PostgreSQL, kein authentifizierter Odoo.sh-Zugang, keine Build-ID/Enterprise-Logs. Commitstatus-Liste leer. Offener PR #1 verweist auf denselben Ausgangs-SHA; nicht gemergt.

## Tatsächliche Teständerungen

Die bislang regulären Mindestbestandstests verlangten ausdrücklich eine native Bestellzeile je Bedarf und bestimmten die Bedarfsmenge ausschließlich aus dem singulären Vorwärtslink. Das widerspricht der verlangten projektübergreifenden Bestellaggregation. Der gemeinsame Testhelfer prüft nun die vollständige Rückwärtsmitgliedschaft, weiterhin den Einzelbedarfslink bei einer einzelnen Zuordnung, exakte Artikelsicht, fehlerfreie bedarfsspezifische Bestellmengen, Summe der nativen Zeilen und unveränderte Angebots-/Technikreferenzen. Die bestehenden Sollmengen bleiben unverändert. Die eigentliche operative Implementierung wird dadurch nicht vorgetäuscht.

Neu: eine reguläre native Negativregression mit 6 Stück à 20 EUR und 4 Stück à 21 EUR; dieselbe Lieferantenartikelnummer darf bei verschiedenen freigegebenen Preisen nicht zu einer Zeile verschmelzen. Erwartet: zwei Zeilen, 204 EUR netto.

Zusätzlich separate echte Odoo-Sollprobe: zwei Projekte mit je 6 bzw. 4 Stück, gemeinsamer Mindestbestand 5 Stück, also 15 Stück zu 20 EUR; erwartete **eine** native Bestellposition, Aufteilung 11/4, Teilbuchung 6, Restbuchung 9, Projektreservierungen 6/4, freier Bestand 5, keine automatische Rechnung, unveränderte Ursprungs-/Technik-EK und Herkunft. Die bisherige 7→3-Probe bleibt unverändert. Beide Diagnosen erzeugen eigene Logs und Abschlussmarker. Nur der genaue 2→1-Zählfehler darf als bekannter, weiterhin offener Fehler ausgewiesen werden, und nur nach dem vollständigen Buchungsnachweis. Ein anderer Fehler oder fehlender Marker führt zum CI-Fehler.

## Tatsächlich lokal geprüft

10/10 isolierte Logprüfertests (7 bestehende, 3 neue) erfolgreich, die Git-Blob-SHAs beider geprüfter Dateien stimmen mit dem Kandidaten überein. Syntaxprüfung der neuen Methodenausschnitte. Keine native Odoo-Ausführung des neuen Kandidaten im Container; neue Community-CI und Odoo.sh/GUI noch offen. Das 2→1-Ergebnis ist nicht als bereits reproduziert auszugeben, bis der neue native Job gelaufen ist.

## Operativer Blocker / nächster Schritt

Die im tatsächlichen Quellcode bestätigte Einzelbedarfsarchitektur besteht weiterhin: `sab_odoo_purchase_bridge_runtime.py` erzeugt eine Command.create pro Bedarf; `sab_odoo_purchase_bridge.py` verwendet die singuläre native Bestellzeilenrelation für Rückverknüpfung, Herkunft, Storno, Zählung und Empfangs-/Rechnungsmengen. `sab_native_purchase_material_validation.py` erzwingt die exakte 1:1-Beziehung, `sab_odoo_stock_bridge.py` übernimmt einen einzelnen Bedarf pro nativer Bewegung, `sab_odoo_purchase_project_status.py` rechnet die gesamte Zeile auf diesen Bedarf um und `sab_minimum_stock_native_ordering.py` lehnt mehrere Bedarfe pro Zeile explizit ab. Die vorhandene freie Lagerartikelaggregation `sab_free_stock_aggregation.py` schließt Projektmaterial bewusst aus.

Eine bloße Zusammenführung von Bestellzeilen würde Materialherkunft, Lagerzuordnung, Mindestbestandsplanung oder Rechnungsmengen beschädigen. Die nächste operative Arbeit muss deshalb eine gemeinsame persistente mengenbezogene Zuordnung und deren operative Adapter für Erzeugung, Bestellfreigabe, Lagerbewegungen, Teil-/Restwareneingang, Rückgabe, Recovery, Mindestbestand und Rechnungsabgleich enthalten. Bereits bestätigte oder historische Belege bleiben unverändert. Keine Freigabe und keine vollständige Benutzerabnahme in diesem Testpaket.
