# Materialmatrix: direkter Artikelaustausch je Verteiler – 19.0.5.178.186

18.12.2026. Ausgang eab82a3eb564a44c5590f3b3a3e06116d0fe69b5, ausschließlich agent/leitfaden-gesamtstand.

## Ausgangsnachweis

- Schnelltests [50331675501](https://github.com/spreyer-prog/sab-p/actions/runs/50331675501) completed/success: tatsächlich gelesene Logs 1647 Python-Tests, 17 JavaScript-Tests.
- Community [50331675481](https://github.com/spreyer-prog/sab-p/actions/runs/50331675481) completed/success: 415 native Odoo-Tests, 8 PostgreSQL-Tests, 4 reale ORM-Konkurrenzszenarien in getrennten Sitzungen, 2 Mindestbestandsprüfungen erfolgreich. GUI Einkauf und dauerhafte Lieferantenzuordnung nachgewiesen.
- Separate verbindliche fachliche Sollproben weiterhin KNOWN_FAIL: 7 statt 3 und 2 statt 1 native Bestellpositionen. Kein Abnahmenachweis der Aggregation.
- GitHub-API verfügbar, keine Statuschecks für Odoo.sh am Ausgangscommit. Chromium 144 gestartet, Odoo.sh-Branch-URL mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Direkter Git-Zugang und Odoo.sh-DNS fehlgeschlagen, lokales Odoo/psql nicht verfügbar. Kein Zugriff auf produktive oder historische Datensätze.

## Operative Änderung

Bei positiven nativen Artikelmengen in bearbeitbaren technischen Verteilern führt der neue Link „Tauschen“ direkt aus der Matrix in den bestehenden auditierten Austauschdialog. Der bisherige Mengenlink, Ergänzung, Einkauf und Sammelauswahl bleiben. Der Server löst ausschließlich den expliziten Verteiler und aktuellen Artikel im Auftrag auf, nutzt die bestehende Rollen-/Stücklistensperre und bestehende unveränderliche Auswahl sowie die vorhandene technische Änderung. Positive aktive Zuordnungen desselben Artikels in genau diesem Verteiler sind die Auswahl; LV/BMK werden zusätzlich im Dialog angezeigt. Null-, entfernte, rein historische, fremde und bereits freigegebene Positionen werden nicht geändert. Keine neue Kosten-/Buchungslogik, keine Rechteerweiterung.

Lokale isolierte Prüfung an den neuen Python-Helferkörpern: 5 Fälle bestanden, Syntaxprüfung der lokalen Ausschnitte erfolgreich; 7 JS-Parserfälle bestanden. Kein vollständiger lokaler Odoo-Lauf. Bestehende Renderer-/Dispatch-Tests erweitert und echte native Regression zur Ein-Verteiler-Änderung, Fremd-/Rollen-/Freigabesperre, Angebotsbasis und Audit ergänzt. Der bestehende echte Community-GUI-Lauf wird um UV1-Tausch nach dem UV3-Technik-/Einkaufsablauf ergänzt: 60→84, UV2 unverändert 60, UV3 Einkauf 80/Technik 90; Summe 224 gegenüber Angebotsbasis 180; alter/neuer Artikel und farbige Abweichungen sowie persistente IDs und Revision prüfen. Neuer GUI-Nachweis verpflichtend, keine bisherige Assertion entfernt. Ausführung im neuen GitHub-Lauf und Odoo.sh-/Enterprise-Abnahme noch offen.

Nächster zentraler Funktionsschritt bleibt die operative Mehrfachallokation bei nativer Bestellerzeugung; diese Änderung fasst keine Bestellpositionen zusammen. Die revisionsübergreifende Nachtragsabrechnung bleibt offen. Kein Merge, kein Force-Push, keine zusätzliche Automation.
