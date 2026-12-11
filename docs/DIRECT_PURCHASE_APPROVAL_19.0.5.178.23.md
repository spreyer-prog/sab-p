# Direkte Bestellfreigabe – 19.0.5.178.23 (11.12.2026)

Ausgangs-SHA: `542529a2748864a3c0ee1e08f6972ca03b65952d`. Ausschließlich Entwicklungsbranch. Keine historischen Daten, keine Migration, keine Änderungen an main.

## Umsetzung
- Die native SAB-P-Freigabeaktion ist jetzt für Entwurf, gesendete Anfrage und bestehende ausstehende Freigaben sichtbar. Die beiden redundanten Formularbuttons sowie die redundante Listenaktion „Bestellungen erzeugen“ sind entfernt. Der geerbte Administrator-XPath für den entfernten Vorlagebutton entfällt. Anfragen, Zusammenführen, Versand, Drucken, Storno und Rechnung bleiben unverändert.
- Die direkte Freigabe führt vor dem nativen Aufruf die vorhandene Bestätigungsvalidierung und Analytikprüfung über alle offenen SAB-P-Belege aus; Lieferantenstammdaten-Update nur bei noch nicht vorgelegten Entwürfen/Anfragen. Artikelgruppenfreigabe bleibt zwingend. Bestehende reine Freigeber-Schreibscope und Rollenprüfung bleiben erhalten.
- Kopfzeilen werden gesperrt und Status neu gelesen. Abgeschlossene und stornierte SAB-P-Bestellungen werden aus dem nativen Freigabeaufruf ausgeschlossen; ein wiederholter Aufruf erzeugt kein zweites Freigabeprotokoll. Native Standardbestellungen werden weiterhin delegiert.
- Alte programmatische Vorlage-/Bulk-Aufrufe bleiben kompatibel, jedoch nicht mehr als notwendiger Bedienweg sichtbar. Keine generelle zweite technische Freigabe neu eingeführt.

## Nachweise und Grenzen
Ausgangs-SHA: GitHub Schnelltests 48759005543 und Community 48759005671 abgeschlossen/success. Gelesene Logs: 624 isolierte Python-Tests, 2 übersprungen; 284 native Tests ohne Fehler, 5 PostgreSQL-Paralleltests erfolgreich. Separate Diagnose weiterhin 7 statt 3 Bestellzeilen und 20 statt 15 bei gemeinsamer Mindestbestandsauffüllung (Batch und sequenziell); nicht gelöst.

Im Kandidaten sechs isolierte Methodenkörper-Regressionen mit gemocktem Recordset lokal erfolgreich: direkter und alter Status, Rollenverweigerung, Batch-Vorprüfung, Wiederholung/Storno, reguläre Delegation, fehlende Ampelfreigabe. Kein lokaler Odoo-Lauf. Drei native Regressionen ergänzt (zwei Anfangszustände mit storable-Artikel, echte reine Freigeberrolle, Wareneingang und Wiederholung; leere Bestellung; Storno). Bestehende native Rot-/Gelb- und Altfreigabetests bleiben erhalten. Native CI des Kandidaten, XML-Vererbungsprüfung, echte Parallelfreigabe und GUI-Abnahme sind offen. Keine vollständige Abnahme behauptet.

Chromium und Playwright starten; Odoo.sh-Aufruf mit ERR_BLOCKED_BY_ADMINISTRATOR. Direkter Git-/HTTP-Zugriff scheitert an DNS; keine authentifizierte Odoo.sh-Sitzung, keine Build-ID, keine Installations-/Serverlogs. Keine Produktivdaten angefasst.

Nächste Arbeit: native CI dieser SHA prüfen; echte Bestellaggregation und gemeinsame Mengenallokation, anschließend Materialmatrix/Nachträge. Die direkten Freigaben dürfen nicht mit tatsächlich erfolgtem Lieferantenversand verwechselt werden.

## Schnelltest-Nacharbeit desselben Pakets
Commit `761eb1dc7fdc86a48b5c645ee1ea2b165a509f5e`: Schnelltests 48767583764, Python-Syntax erfolgreich, JavaScript erfolgreich, isolierte Python-Suite 3 Fehler bei 624 Tests / 2 übersprungen. Gelesene Fehler: bestehendes Fake-Recordset in test_signal_purchase_transition.py kennt flush_recordset nicht. Die Testumgebung ergänzt die nun tatsächlich verwendeten Flush-/Kopf-Sperr-/Cache- und Recordset-Operationen sowie native Status-/Audit-Simulation. Die bisherigen Sicherheitsassertionen wurden auf den erweiterten Ablauf präzisiert, nicht entfernt. Zwei zusätzliche Tests sichern direkten Draft-/Sent-/Altstatus, Wiederholung und Validierung des gesamten Batch vor Lieferantenänderungen. Alle acht Methoden der Testklasse lokal im isolierten Kandidaten bestanden. Produktivlogik und Modulversion unverändert; native Community-Integration des Funktionscommits läuft zum Zeitpunkt dieser Nacharbeit noch. Beide GitHub-Prüfungen des neuen HEAD erneut abwarten/prüfen; kein Odoo.sh-Nachweis.
