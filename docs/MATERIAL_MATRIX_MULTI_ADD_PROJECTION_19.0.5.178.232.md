# 20.12.2026 – 19.0.5.178.232: Kostenvorschau bei Sammelergänzung

Ausgangscommit: `61ef5f725727242939781625485a4751acf59a53`, Branch `agent/leitfaden-gesamtstand`.

## Ausgangsnachweise

- Schnelltests 50672510095 und Community 50672510098 completed/success, Joblogs 156359569543, 156359569801, 156359569519 tatsächlich gelesen. 1935 Python-Tests, 21 JS, 437 native Odoo-Tests ohne Fehler, 8 PostgreSQL, zwei Mindestbestandsproben PASS, Live-Matrix-GUI inklusive Lieferantenauswahl, Mengenänderung, Ersatz, Entfernung und Sammelergänzung PASS.
- Native Aggregationsproben: KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine fachliche Aggregationsabnahme.
- Offener PR #1; keine Änderung an main. Keine Combined-Status-Einträge des Ausgangscommits. GitHub-API verfügbar; direkter Git-Checkout DNS-Fehler, Chromium 144.0.7559.96 gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log gelesen. Keine lokale Odoo-/PostgreSQL-Runtime.

## Operative Änderung

Sammelergänzung in der technischen Materialmatrix zeigt zusätzlich vor dem Speichern die geplanten vollständigen Material-EK je Verteiler und für den Auftrag. Dieselben tatsächlichen Schrankstücklisten, unveränderlichen Angebots- und Technikreferenzen und dieselbe Kostenanzeige wie im bestehenden Matrixmodell werden benutzt; Beschaffungskopien werden nicht addiert. Unbekannte Preise bleiben explizit unbekannt, optionale Kosten separat. Auswahl und aktuelle Revision werden überprüft, keine Sudo-Leserechte. Vorschau enthält keine Schreibaktion. Nicht ausgewählte Verteiler bleiben unverändert. Die eigentliche Aktion behält ihre vorhandenen transaktionsgeschützten Rollen-, Revisions-, Mengen-, Preis- und Auditprüfungen. Kein historischer oder produktiver Datenzugriff.

Beispiel: Angebots-EK 180, aktueller EK 164, geplante Ergänzung UV1/UV2 je 2 × 13, neuer EK 216; UV1=110, UV2=26, UV3=80; freigegebene UV3-Technikbasis 90 bleibt unverändert. Der Umfang ist ausdrücklich der aktuelle Auftrag, nicht andere Aufträge desselben Projekts.

## Prüfungen

6 lokale isolierte Tests des tatsächlichen neuen Projektionshelfers mit synthetischen Materialzeilen erfolgreich; Syntax der isolierten Kandidatenfragmente und XML-Ausschnitt geprüft. Bestehende native Regression um Kostenvergleich 180→232 erweitert, neue native Regression für unbekannten Bestands-EK und dynamische Mengenänderung ergänzt. Bestehender echter Community-Browsertest prüft nun zusätzlich die sichtbaren vier verbindlichen Summenzeilen und unveränderte gespeicherte Kosten vor Bestätigung. Neue vollständige CI und Enterprise-/Rollenabnahme noch offen. Keine vollständige Abnahme aus lokalen Tests ableiten.

## Offener Kernumbau

Persistente Mehrfachallokation bleibt offen: Bestellerzeuger erstellt weiter eine Zeile pro Bedarf, Materialidentität, Mengenfortschritt, Stock-Move-Zuordnung, Mindestbestand, Storno, Ampel und Rechnungszuordnung greifen auf einzelne Bedarfsrelationen zu. Kein isoliertes Entfernen der Singleton-Schutzprüfungen; nächste zusammenhängende operative Änderung muss alle diese Grenzen beachten. Revisionsübergreifende Abrechnung und Odoo.sh-Abnahme weiter offen.
