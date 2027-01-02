# 20.12.2026 – 19.0.5.178.231: Artikelgebundener EK und Einheit bei Sammelergänzung

Ausgang: 7d7eace84e75775beec6d53a471e583910bb9c1e, ausschließlich agent/leitfaden-gesamtstand.

## Tatsächlicher Ausgangsnachweis

- Schnelltests [50666046705](https://github.com/spreyer-prog/sab-p/actions/runs/50666046705) und [Community 50666046694](https://github.com/spreyer-prog/sab-p/actions/runs/50666046694) abgeschlossen/success. Gelesene Logs: 1928 Python-Tests, 21 JS-Tests, 436 native Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, vier reale ORM-Parallelszenarien, zwei Mindestbestandsprüfungen. LIVE_MATRIX_GUI_MULTI_ADD_PASS: UV1=110 UV2=26 UV3=80, Angebotsbasis 180, aktuell 216, UV3 Technik 90. Weitere GUI- und Rollenprüfungen der Matrix bestanden.
- Separate native Aggregationsdiagnosen erneut 7 statt 3 und 2 statt 1. Diese KNOWN_FAIL-Ergebnisse sind keine Abnahme.

## Operative Änderung

Die Sammelergänzung zeigte vorher bei Artikelwechsel weiterhin den früher eingegebenen Preis; die Vorschau akzeptierte einen positiven Preis auch ohne geeigneten Materialartikel. Der tatsächliche Dialog zeigt jetzt die Lagereinheit des ausgewählten Artikels, schlägt den positiven Standard-EK im Auftragsunternehmen vor und verlangt die erneute Bestätigung nach Artikelwechsel. Direkte Server-Schreibzugriffe ohne neuen Preis dürfen keinen fremden alten EK übernehmen. Nur bei expliziter Bestätigung eines numerisch identischen neuen Vorschlags wird diese beibehalten. Preise bleiben überschreibbar; fehlende oder unzulässige Vorschläge werden nicht als kostenlose Artikel bestätigt. Vorschau und operative Aktion verwenden dieselbe Artikel-/Einheitenprüfung. Unterstützt weiterhin Stück, Meter und Kilogramm. Kein Lieferantenpreisversprechen; Standard-EK ist nur ein zu prüfender Vorschlag. Unveränderte Angebots-/Technikreferenzen und keine historische/produktive Änderung.

## Prüfungen

Lokal: 14/14 isolierte tatsächliche Methodenprüfungen (7 neue, 7 bestehende) bestanden. Ausgangsvergleich mit neuem Test: 10 fehlgeschlagene Assertions/Subtests und 7 Errors aufgrund fehlender neuer Vorschau-/Onchange-Funktionen. Python-Syntax des Kandidatenmodells und beider isolierter Testdateien sowie native/GUI-Testfragmente; XML-Fragment syntaktisch gültig. Drei lokal geprüfte Blobs vor Veröffentlichung identisch verifiziert: Modell 944082e893f3a1e24b718cedfb2548eef5980d24, Tests fd98f1d0c0cae9568478618f91163e6f7cc75311 und bc4045d06f110a428e6e900e7ff20ef2b50e4976.

Neue native Regression für Produktwechsel 17 EUR/Stück auf 13 EUR/Meter, Preis unbekannt, Service abweisen, manuelle 15 EUR/Meter, zwei Verteiler 60→90 und unveränderte Angebotsbasis. Bestehende echte Community-GUI ergänzt um Produktwechsel 14→13 und sichtbare Einheit; positiver Marker der Sammelergänzung nun verpflichtend im bestehenden Workflow. Kandidaten-CI und Enterprise-/GUI-Nachweise offen. Keine lokale Odoo-/PostgreSQL-Laufzeit.

## Umgebung und offene Arbeit

GitHub-API verfügbar, offener PR #1 unverändert, direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144.0.7559.96 tatsächlich gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log gelesen. Keine Combined-Status-Einträge des Ausgangscommits. Isolierter SHA-basierter Arbeitsstand, keine Änderung an main, keine neue Automation.

Nächster großer operativer Schritt bleibt die echte native Mehrfachallokation. Die aktuelle Quellcodeprüfung bestätigt: sab_purchase_material_allocation.py erzwingt genau eine Zeile pro nativer Bestellposition, sab_native_purchase_material_validation.py verlangt reziproke Einzelidentitäten und sab_odoo_stock_bridge.py übernimmt nur eine Bedarfsidentität je Lagerbewegung. Diese Schutzmechanismen dürfen nicht isoliert aufgehoben werden. Bestellerzeugung, Bedarfsstatus, bewegungsbezogene Mengenallokation, Retouren und Rechnungszuordnung gemeinsam umstellen; keine historische Rückmigration ohne geprüften Ablauf. Diese Änderung schließt die Aggregationsfehler nicht.
