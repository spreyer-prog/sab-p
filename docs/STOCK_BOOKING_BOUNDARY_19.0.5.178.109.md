# 19.0.5.178.109 – Automatische Lagerbrücke nur für neu abgeschlossene Bewegungen

15.12.2026, Ausgangs-HEAD `0855193f75c1239362aa4642fde1f5191c89fb8d`.

## Befund und Korrektur

Im tatsächlichen Quellcode rufen die Lagerbrücke und der separate Retouren-Finalizer nach dem nativen `_action_done` die Spiegelung auch für schon vorher abgeschlossene zugeordnete Bewegungen auf. Vorhandene vollständige Ledger-Ereignisse sind zwar gegen erneute Verarbeitung abgesichert; eine historische Bewegung ohne Spiegelereignis kann aber auf diesem Weg erneut an die Buchungsbrücke gelangen. Zusätzlich beziehen zwei nachgelagerte Status-Synchronisierungen alte oder stornierte Bewegungen ein. Dieser Befund ist eine reproduzierte isolierte Aufruflücke, kein Nachweis bereits verfälschter Produktivbestände.

Die drei operativen Finalizer verwenden jetzt dieselbe vor der nativen Buchung erfasste Menge abgeschlossener Bewegungs-IDs. Ausschließlich während des aktuellen Aufrufs abgeschlossene Bewegungen (einschließlich neuer Split-IDs) werden automatisch geprüft, gespiegelt und für den Materialstatus herangezogen. Die bestehenden Prüfungen, Transaktionsgates, Reservierungen, Netto-EK-Umrechnung, native Odoo-Buchung und die idempotente Retouren-Fallbackbrücke bleiben bestehen. Keine automatische historische Reparatur, keine neuen Rechte oder Änderung von Bestellmengen.

## Nachweise und Grenzen

- Ausgangs-Schnelltests [49458248070](https://github.com/spreyer-prog/sab-p/actions/runs/49458248070): success, 1205 Python-Tests, 6 übersprungen (1199 bestanden), JavaScript success. Logs gelesen.
- Letzter Modulcode-Commit 44ad0ac9d6fb640b301dac4d1f6f0612345ff7b7: [Community 49451059341](https://github.com/spreyer-prog/sab-p/actions/runs/49451059341) success, 368 native Tests, 5 PostgreSQL-Prüfungen und 2 Mindestbestandsproben PASS. Separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Der reine Test-/Doku-HEAD hat keinen neuen Community-Lauf ausgelöst.
- Lokal: acht isolierte Tests mit Modelldoppeln und dem rekonstruierten unveränderten bzw. korrigierten Retouren-Finalizer; Ausgang 4 Failures (historische IDs fälschlich weitergegeben), Kandidat 8/8 bestanden. Syntaxprüfung der lokalen Dateien und neuen nativen Testmethode bestanden. Kein nativer Odoo-Lauf lokal.
- Neue echte Odoo-Regression im bestehenden Stock-UoM-Testpaket: synthetische Teil-/Restlieferung 2+4, Retoure 1, neue native Recordsets gegenüber vorher gebuchten IDs, Nettoempfang und Reservierung 5, eindeutige Ledger-Ereignisse und unveränderte Kostenbasis. Kandidaten-CI noch offen; gemischte Finalizer-Recordsets bislang nur isoliert getestet.
- Direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen; SHA-basierte isolierte Dateikandidaten über GitHub-API. Chromium gestartet, Navigation nach Zeitlimit ohne DOM-Ergebnis beendet; keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log verfügbar. Ausgangs-Commitstatus leer. Offener PR unangetastet, keine Produktivdaten, kein Merge/Force-Push.
- Weiterhin keine operative Mehrfachallokation oder 7→3-Aggregation, keine vollständige Abnahme.
