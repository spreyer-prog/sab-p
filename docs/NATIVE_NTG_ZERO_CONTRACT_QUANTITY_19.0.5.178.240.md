# SAB-P 19.0.5.178.240 – keine neue Abrechnung beauftragter Nullmengen

Ausgang: `53103386879073a56014a45b189d6631f782bc22`, ausschließlich `agent/leitfaden-gesamtstand`. Modulversion .239 → .240.

## Befund und Korrektur

In `_closes_original_quantities` wurden normale Vertragspositionen mit exakt null bestellten Einheiten vor jeder Prüfung übersprungen. Eine aktuelle native Rechnung mit Link auf eine solche Position konnte daher dem mengen- und wertbezogenen NTG-Abrechnungsschutz entgehen, selbst bei weiter offenen anderen Vertragspositionen. Die lokale Reproduktion benutzt die gelesenen Methodenausschnitte; kein Beweis einer bereits fehlerhaft gebuchten historischen Rechnung.

Nun wird für die normale Nullmengenposition jede aktuell zu buchende Kundenrechnungszeile gegen ihre exakte Vertragsidentität, Produkt, Firma, Währung, Empfänger und Einheit geprüft. Sobald umgerechnete Menge oder Nettobetrag von null abweichen, ist die Buchung gesperrt; kleinste positive Mengen werden nicht durch Mengenrundung verborgen. Das gilt auch nach erledigter NTG-Prüfung über den bestehenden operativen `account.move._post`-Pfad. Historische Belege und nicht zu buchende Entwürfe der Nullmengenposition werden nicht verändert oder neu abgewickelt. Echte Null-/Null-Zeilen, native Abschlagspositionen, normale Teilrechnungen, Korrekturbelege und bisherige Behandlung negativer Vertragsmengen bleiben im bestehenden Ablauf; die Änderung führt keinen neuen Abrechnungstatbestand ein. Eine spätere abrechenbare Änderung braucht die verbindliche Vertragsgrundlage.

## Prüfungen

Ausgangs-SHA: Schnelltests 50746443974 completed/success, tatsächliche Logs 1986 Python-Tests OK und 21 JS-Prüfungen. Kein eigener Community-Lauf für den Test-only-Ausgang; vorherige Community 50738939791 auf d5cb0ae5f795952a35c04597d87b1aa11855761d completed/success, 444 reguläre Odoo-Tests, 8 PostgreSQL-Prüfungen, 2 Mindestbestandsprüfungen. Separate native Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine Abnahme durch allgemeines grünes CI.

Lokal tatsächlich ausgeführte zehn isolierte Prüfungen der ausgelesenen und entsprechend geänderten Methodenausschnitte: auf Ausgang fünf Fehler (positive Rechnungsmenge, kostenlose Menge, kleine Menge, Nettobetrag ohne Menge, mehrdeutiger Link), auf Kandidat 10/10 erfolgreich. Positive Teil-/Schlussmengenerkennung, Null-/Null-Zeile, historische und fremde Entwürfe sowie Abschläge bleiben berücksichtigt. Python-Syntax der lokal geprüften Ausschnitte erfolgreich. Diese Prüfungen sind keine lokale Odoo-Integration; keine vollständige lokale Datei- oder Modulsyntaxprüfung behauptet.

Die bestehende native Regression `TestSabStandardPurchaseBridge.test_purchase_ntg_pending_blocks_native_final_post` wird um eine echte synthetische Nullmengenposition, eine aktuelle Rechnungszeile mit Menge 1 und Nettobetrag 100, offene und erledigte Review-Zustände, unveränderte Vertragsdaten und Rollback ergänzt. Die bisherigen regulären Teil-/Abschlags- und Retouren-/Gutschriftprüfungen bleiben erhalten. Die neuen vollständigen GitHub-Läufe und die Enterprise-Abnahme sind noch offen.

## Umgebung und Übergabe

GitHub-API verfügbar, direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144.0.7559.96 tatsächlich gestartet, Navigation zum vorgegebenen Entwicklungsbranch ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log, kein lokales Odoo/PostgreSQL. Kein Produktivzugriff. Kein Merge/Force-Push. Keine zusätzliche Automation.

Die Korrektur betrifft nur den bestehenden NTG-Vertragsbuchungsschutz und ist **keine** vollständige revisionsübergreifende Abrechnung. Die native Bestellaggregation bleibt das zentrale offene Funktionspaket; die dokumentierten 7→3- und 2→1-Tests verlangen persistente Mehrfachallokation, exakte getrennte Lagerbewegungen und geprüften Rückfluss in Bedarf, Retoure und Abrechnung. Keine vollständige Abnahme.
