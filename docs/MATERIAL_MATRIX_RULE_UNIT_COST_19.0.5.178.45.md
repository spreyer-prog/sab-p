# Materialmatrix: aktuelle Artikelregel und EK je Einheit – 19.0.5.178.45

Ausgang: `f285eadfdc16cb143da40a6b58732e14330472eb`. Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand.

Operative Auftrags- und Einkaufs-Gesamtstücklistenmatrix zeigt aktuelle Artikel-Ampel mit gelber Bestellgrenze in Produktreferenzeinheit sowie Angebots-/Technikmengen und drei mengen­gewichtete Netto-EK je Einheit (vier Dezimalstellen); XLSX übernimmt diese Spalten numerisch bzw. als Regeltext. Keine Ampelfreigabe durch die Anzeige, keine historische oder produktive Datenänderung. Acht isolierte lokale Prüfungen erfolgreich (vier Helper- und vier Render-/XLSX-Rundlaufprüfungen mit dem Kandidatencode); zusätzliche native Regressionen ergänzt, native Integration noch offen. Ausgang 178.44: 318 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben bestanden; native Aggregation weiterhin 7 statt 3. Neue CI, Odoo.sh und GUI offen.

## Fachliche Grenzen

- Bestehende Summen und dynamische Verteilermengen bleiben erhalten; die neuen EK je Einheit sind mengen­gewichtete Mittelwerte je Artikel/Einheit/Optionalstatus, keine neuen Lieferantenpreise.
- Fehlende Referenzen bzw. unbekannte positive EK werden nicht als null ausgegeben. Kein Preis je Einheit bei bekannter Nullmenge.
- Ampelstatus kommt aus dem aktuellen lesbaren Produktstamm, nicht aus alten Snapshots. Bei fehlenden/widersprüchlichen Regeln nicht Grün anzeigen. Die gelbe Grenze bezieht sich auf die Produktreferenzeinheit der Bestellung und nicht auf die gegebenenfalls abweichende Matrixeinheit. Bestehende serverseitige Freigabe und Mengenaggregation bleiben maßgeblich.
- Auftrags- und Paketmatrix nutzen denselben Renderer und die gleichen Excel-Spalten. Keine neuen Rechte oder sudo-Aufrufe.
- Browserstart erfolgreich; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Direkter Git-Zugriff DNS blockiert, GitHub-API verfügbar; keine lokale Odoo/PostgreSQL-Laufzeit. SHA-basierter isolierter Kandidat. CI des Kandidaten und echte GUI/Rollenabnahme noch zu prüfen.
- Native Bestellaggregation, Liefer-/Retourenmehrfachallokation und Nachtrags-/Abrechnungsworkflow nicht als abgeschlossen behandeln.
