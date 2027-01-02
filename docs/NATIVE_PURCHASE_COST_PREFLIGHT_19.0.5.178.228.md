# 19.0.5.178.228 – Projekt-EK vor Freigabe und Versand prüfen

Ausgang 4d6bdd37fac217ceb042ad49751c61da129cdaf4, nur Entwicklungsbranch agent/leitfaden-gesamtstand.

## Operative Korrektur

Die vorherige Prüfung .227 erkennt ungültige Projekt-EK erst beim Wareneingang. Der tatsächlich vor Freigabe und offenem Versand genutzte Lieferantenquellen-Preflight prüfte Artikel, Firma, Währung und Lieferant, aber nicht die Preis-/Rabattkombination und deren Umrechnung in die Bedarfseinheit. Dieselbe operative Preisfunktion wird jetzt in beiden Pfaden aufgerufen; ungültige negative/nicht endliche Preise, Rabatt über 100 Prozent und nicht endliche/negative umgerechnete EK werden abgewiesen. Expliziter Nullpreis, 100 Prozent Rabatt, zulässige negative Rabatte als Zuschlag und Verpackungseinheiten bleiben zulässig. Keine Preisänderung durch den Preflight; ungültiger Entwurf darf zur Korrektur geöffnet bleiben. Keine historische Neubewertung und keine Änderung der Angebots-/Technikbasis.

## Tatsächliche Nachweise

Ausgang .227: GitHub Schnelltests 50641055593 und Community 50641055553 completed/success. Gelesene Logs: 1912 Python-Tests gemeldet; 434 native Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, vier unabhängige ORM-Parallelfälle, 2 Mindestbestandsprüfungen, Community-Matrix-GUI inklusive direkter Mengenänderung, Lieferantenzuordnung, Austausch und Entfernung PASS. Separate Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.
Neun lokale isolierte Tests der tatsächlichen Bewertungsfunktionen und des Preflight-Methodenkörpers erfolgreich; Ausgang ohne neuen Preflight-Aufruf 11 fehlgeschlagene Assertions/Subtests. Syntax der lokal geprüften Fragmente erfolgreich. Bestehende native Regression mit zwei synthetischen ungültigen Bestellpreisen erweitert; neue vollständige CI und Enterprise-/GUI-Nachweise offen. Keine echte lokale Odoo-Laufzeit.

## Grenzen / konkreter Aggregationsbefund

Die Quellcodeprüfung auf dem tatsächlichen Ausgangs-SHA bestätigt die gegenseitige Abhängigkeit: sab_odoo_purchase_bridge_runtime.py action_create_standard_purchase_orders erzeugt eine Zeile pro Bedarf; sab_purchase_material_allocation.py _assert_allocations erzwingt genau eine persistierte Zeile je Bestellposition, _sab_requirement_for_new_stock_move liefert genau eine Anforderung; sab_purchase_line_assignment_guard.py schützt einzelne Bedarfsidentitäten; sab_native_purchase_material_validation.py _assert_reciprocal_purchase_links und _requirement_display_quantities sowie sab_odoo_purchase_project_status.py verwenden denselben Einzelbezug. sab_odoo_purchase_bridge.py enthält außerdem einzelne Many2one-Bezüge an stock.move und account.move.line. Die Aggregation ist deshalb erst gemeinsam mit mengenbezogenen, transaktional geschützten Mehrfachzuordnungen, Mengenabgleich und Bewegungs-/Rechnungszuordnung aktivierbar. Keine Änderung der Einzelzuordnung oder Behauptung einer operativen Aggregation. Revisionsübergreifende Nachtragsabrechnung weiterhin offen.

Chromium 144 gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; Git-/Odoo.sh-DNS fehlgeschlagen. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log gelesen. GitHub-API verfügbar, SHA-basierter isolierter Arbeitsstand; bestehender PR #1 unangetastet. Keine Änderung an main, keine Produktivdaten.
