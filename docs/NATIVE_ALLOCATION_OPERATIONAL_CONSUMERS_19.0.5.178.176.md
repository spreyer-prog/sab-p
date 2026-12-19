# Persistierte Materialzuordnung an operativen Buchungsgrenzen – 19.0.5.178.176

Ausgang c95df72fc6fb04098a5e3083ca02dbd2eae8a97d auf agent/leitfaden-gesamtstand.
Die Community-Integration 50227499216 ist erfolgreich abgeschlossen (407 reguläre native Tests, null Failures/Errors, fünf PostgreSQL-Tests, zwei Mindestbestandsproben und echte Matrix-GUI einschließlich dauerhafter Lieferantenzuordnung). Schnelltests 50227499209: 1587 Python-Tests erfolgreich, JavaScript erfolgreich. Die getrennten Aggregationsproben melden weiterhin 7 statt 3 und 2 statt 1. Die zuvor rote Entwurfsverschiebung besteht in .175.

Operative Übernahme der in .174 angelegten persistierten Zuordnungen:
- Neue native Lagerbewegungen beziehen die geprüfte Materialquelle aus dem persistierten Datensatz; die Rückgabe des Bedarfs verwendet die ursprüngliche Benutzerumgebung, nicht sudo. Historische nicht markierte Einzelzuordnungen behalten den bestehenden Pfad. Keine Mengenänderung.
- Neue Lieferantenretouren prüfen den Zuordnungsnachweis vor der Klassifikation als Projekt oder freier Bestand. Das gilt auch beim Buchen nach vorher korrekt erzeugtem Retourenentwurf. Die bestehende ursprüngliche Bewegungsidentität bleibt verbindlich.
- Vor der Buchung einer fälligen Eingangsrechnung oder Gutschrift werden nach den vorhandenen Produkt-Transaktionssperren die gespeicherten Zuordnungen geprüft; eine Drei-Wege-Abweichungsfreigabe kann einen Zuordnungsfehler nicht übergehen. Keine automatische Rechnung und keine historische Rechnungsänderung.
- Die operative gemeinsame automatische Mindestbestandsauffüllung prüft die gespeicherten Zuordnungen aller berücksichtigten aktiven nativen Bestellpositionen vor der Berechnung. Keine zusätzliche Bestellung aufgrund eines ungeprüften Zuordnungsstands.
- Bestehende Einzelzuordnungsregel bleibt aktiv. Noch keine gruppierten Projektbestellzeilen; beide Aggregationsproben bleiben unverändert.

Isolierte lokale Prüfungen mit ausgelesenen tatsächlichen Methodenkörpern und synthetischen Testobjekten: 9 Tests bestanden (Vorgängermethoden 8 fehlgeschlagene Prüfungen); drei zusätzliche Ausschnittprüfungen der Mindestbestandsgrenze bestanden. Syntaxprüfung der lokalen Ausschnitte und des neuen isolierten Tests bestanden. Bestehende native Tests für RFQ/Materialzuordnung, Retoure mit Wiederbuchung, Rechnung und gemeinsame Auffüllung mit synthetischer fehlender Zuordnungszeile erweitert. Die neuen vollständigen GitHub-Läufe und die Enterprise-Abnahme stehen noch aus; die lokalen Prüfungen sind keine echte Odoo-/PostgreSQL-Ausführung.

Direkter Git- und Odoo.sh-HTTP-Zugriff scheitern an DNS. Chromium 144.0.7559.96 tatsächlich lokal gesteuert; Navigation zum angegebenen Entwicklungsbranch ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs, kein lokales Odoo. Ausschließlich dieser Entwicklungsbranch, keine Produktivdaten und keine historische Datenkorrektur.

Nächster Schritt: tatsächliche native Regressionen bestätigen; mehrere mengenbezogene Quellen je nativer Bestellposition samt exakter Bewegungsaufteilung und Mengen-/Kostenstatus je Bedarf integrieren. Die bisherige Einzelzuordnung bleibt bis dahin verbindlich; keine vollständige Abnahme.
