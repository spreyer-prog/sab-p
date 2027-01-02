# 20.12.2026 – Kundenbeauftragungsnachweis an geprüften Nachtragsumfang binden (19.0.5.178.217)

Ausgangs-SHA: `01de88c09977d8adf4e28a8c4de83d19195719b6`. Ausschließlich agent/leitfaden-gesamtstand.

## Operativer Fehlerpfad und Korrektur

Vorher akzeptierte der Schreibpfad einen bloßen Textnachweis. Der spätere
Freigabepfad prüfte zwar die aktuelle Kalkulation auf Konsistenz, verglich sie
aber nicht mit dem bei Erfassung des konkreten Kundenbeauftragungsnachweises
geprüften Umfang. Eine in sich konsistente nachträgliche Text-, Mengen- oder
Preisänderung konnte dadurch einen anderen Umfang mit dem alten Nachweis
dokumentieren.

Der bestehende kalkulations- und materialbezogene Snapshot-Builder wird nun
sowohl beim expliziten Speichern des Nachweises als auch nach den vorhandenen
Transaktionssperren bei der dokumentierten Kundenbeauftragung verwendet.
Der private, nicht kopierte Vorschlag enthält Nachweistext, Ursprungsauftrag,
Währung, aktiven Materialstand sowie ausschließlich neue NTG-Kalkulationszeilen
einschließlich Menge, Preis, Text und Herkunft. Der Vorschlag ist nicht direkt
änderbar; Feldlesezugriff nur Vertriebsleitung/Systemadministration.
Ein gespeicherter, aber noch unvollständiger Nachweis bleibt als Text erhalten,
autorisiert jedoch keine spätere Freigabe. Bei Änderung des Umfangs oder einem
alten Nachweis ohne Vorschlag muss der Nachweis nach erneuter fachlicher Prüfung
gespeichert werden. Die abschließende dokumentierte Entscheidung leert den
Vorschlag. Bereits dokumentierte Entscheidungen und deren Wiederholungsprüfung
bleiben unverändert.

Keine automatische Vertragsänderung, kein Kundenversand, keine Rechnung,
keine Änderung von Ursprungsangebot, Bestellungen oder historischer Buchung.
Noch keine verbindliche revisionsübergreifende Fakturierung.

## Nachweise

- GitHub-Ausgang: Schnelltests 50561712081 success (Python 1837 ausgeführte
  Tests, JS 21/21), Community 50561712061 success (430 native Odoo-Tests,
  8 PostgreSQL-Tests, 2 Mindestbestandsdiagnosen PASS).
- Tatsächliche separate Aggregationsdiagnosen am Ausgang: KNOWN_FAIL_7_INSTEAD_OF_3
  und KNOWN_FAIL_2_INSTEAD_OF_1. Keine fachliche Freigabe.
- Lokal acht isolierte Tests mit den exakt gleichen drei neuen Helper-Rümpfen,
  synthetischen Record-Doubles und substituierten vorhandenen fachlichen
  Prüfungen erfolgreich. Syntax der neuen Helper und isolierten Testdatei
  geprüft. Kein lokaler vollständiger Checkout oder Odoo-Laufzeit.
- Bestehende native Regression in test_bom_material_control.py erweitert:
  Nachweis speichern, synthetischen gültigen Kalkulationstext ändern,
  alte Beauftragung sperren, neu speichern, danach dokumentieren; geschützte
  Vorschlagsschreibzugriffe, unvollständige Kalkulation und unveränderte
  Ursprungs-/Beschaffungsdaten. Neue native CI und Enterprise noch nicht
  nachgewiesen.
- Chromium/Playwright tatsächlich gestartet, Odoo.sh-Navigation
  ERR_BLOCKED_BY_ADMINISTRATOR. Direkter Git- und Odoo.sh-DNS fehlgeschlagen,
  keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log
  abrufbar. GitHub-API funktionierte.

## Weiter offen

Die zwei nativen Aggregationsfehler erfordern eine gemeinsame Umstellung
von persistenter Einzelzuordnung, Bestellerzeugung, gegenseitiger
Bedarfsidentität, Lagerbewegungszuordnung und exakter Empfangsmengenermittlung.
Keine Aufhebung der Einzelzuordnung ohne vollständigen operativen Schutz.
Revisionsübergreifende Abrechnung und Enterprise-/Rollenabnahme bleiben offen.
