# Materialmatrix: technische Sammelbearbeitung – 19.0.5.178.71

Ausgang: `aab61cb386ba2badc7641ff1442fde23ae397f38`. Ausschließlich `agent/leitfaden-gesamtstand`; kein Merge, keine historischen Bestell-/Lager-/Rechnungsänderungen.

## Funktion und Grenze

Auftrag bzw. Projekt → Gesamtmaterialmatrix → Artikel → „Technik: alle bearbeitbaren Zuordnungen“. Der Link erscheint nur, wenn mindestens zwei aktuell technisch bearbeitbare Verteiler positive Mengen dieses Artikelschlüssels enthalten. Server löst den Schlüssel erneut anhand des aktuellen Auftrags auf; keine fremden Verteiler, keine historischen oder entfallenen Zeilen. Bei nur noch einem passenden Verteiler ist erneutes Laden erforderlich. Die bestehende Einkaufs- und Lieferantennavigation bleibt erhalten.

Native Odoo-Listenansicht mit Mehrfachauswahl und multi_edit. Menge ist ausdrücklich **je Materialzuordnung**, nicht je Verteiler-Gesamtsumme. Mehrere Zuordnungen eines Verteilers bleiben getrennt. Mengen, Netto-EK und Bemerkung können ausgewählt bearbeitet werden. Produkt, Einheit, Optionalstatus, Lieferant und LV sind in dieser Sammelliste schreibgeschützt; für Identitätswechsel vorhandenen Einzelpositionseditor nutzen (kein blinder Sammelaustausch mit altem Lieferantenpreis). Keine neue Materialdatenbank und keine zweite Technikfreigabe. Bestehende technische CRUD-Rechte, Transaktions-/Revisionssperren, Kostenbasis und Audit bleiben maßgeblich. Eine native Mehrfachauswahl im Browser ist gesondert abzunehmen.

## Nachweise

- Aktueller Ausgangs-HEAD live gelesen. GitHub-Schnelltests 49106275328 und Community 49106275406 erfolgreich; Logs der Jobs 151055507774, 151055507991 und 151055507940 gelesen. 964/967 Python (3 übersprungen), JS-Prüfungen, 343 echte Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsprüfungen erfolgreich. Separate Aggregation weiterhin 7 statt 3.
- Lokal sechs isolierte Prüfungen des neuen Selektor-/Render-Blocks mit Ersatzobjekten und vier JS-Selektorprüfungen erfolgreich. Python-Syntax der isolierten Kandidatenfragmente geprüft. Neue Repository-Regressionen für Renderer, Widget und nativen Mehrfach-Write samt Audit, unveränderlicher Angebotsbasis und Abweisung falscher/veralteter Selektoren ergänzt. Neue native CI und tatsächlicher Browserdialog noch nicht nachgewiesen.
- Chromium/Playwright startete; Odoo.sh-Einstieg scheitert mit ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, aktuelle Build-ID, Entwicklungs-URL oder Serverlogs abrufbar. Git-Transport scheitert an DNS, GitHub-API verfügbar. Isolierter SHA-basierter Arbeitsstand; Veröffentlichung mit erwartetem Remote-HEAD. Lokales PostgreSQL/Odoo nicht vorhanden.
- Kein Sammelaustausch von Artikelidentitäten über mehrere Verteiler, keine native Bestellaggregation, keine Freigabe zur revisionsübergreifenden Abrechnung. Diese sowie die GUI-/Rollenabnahme bleiben offen.
