# Wareneingangskorrektur – 19.0.5.178.151

Ausgang: c7c031020ea7a908cd6016779a008d0ade2f387b, ausschließlich agent/leitfaden-gesamtstand.

## Funktion (Änderungspunkte 4 und 11)

Ein abgeschlossener direkter SAB-P-Wareneingang erhält die Aktion "Wareneingang korrigieren". Die bestehende native Retourenmaske wird mit eigener, ausdrücklich bestätigter Korrekturaktion und Pflichtbegründung verwendet. Es wird keine Buchungshistorie umgeschrieben: native Gegenbewegung mit to_refund, danach bedarfsgerechte Wiederöffnung fehlender Restmengen über die bestehende Wiederherstellungslogik, in einer Transaktion. Bestellmengen, Preise und Rechnungszuordnungen bleiben unverändert. Rechnungserstellung während der Aktion ist gesperrt. Korrekturbeleg enthält Ursprungsbeleg, Grund, Benutzer, Datum und offenen Restwareneingang. Direktes Setzen der Auditfelder ist gesperrt.

Rollen: bestehende Einkaufs- und Lagerbuchungsberechtigung, aktive Firma. Die Korrektur ist absichtlich auf eindeutige direkte einstufige Lieferanteneingänge mit konfigurierter Rücknahmeroute und vollständig zuordenbarem eigenem Bestand begrenzt. Chargen, Seriennummern, Pakete, Fremdbestand, unklare Historien und konkurrierende offene Vorgänge sind nicht freigegeben. Keine automatische Korrektur alter Datensätze, keine zusätzliche Bestellung, keine zusätzlichen ACLs.

## Prüfung und Abnahmegrenzen

Am Ausgangscommit tatsächlich gelesen: Schnelltests 49914521059 (1440 Python-Tests erfolgreich, JavaScript erfolgreich); Community 49914520934 (390 Odoo-Tests, keine Fehler, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsprüfungen erfolgreich). Beide separaten Aggregationsdiagnosen bleiben KNOWN_FAIL: 7 statt 3 sowie 2 statt 1. Der frühere Docker-Hub-Blocker trat im Ausgangslauf nicht mehr auf.

Kandidat: 14 isolierte Prüfungen der Mengen-/Einheitengrenzen, Restmengen, Auditfeldsperre und View bestanden; Python-Syntax und XML geparst. Keine lokale Odoo-Laufzeit. Native Regression in TestSabStandardPurchaseSupplierReturn ergänzt (synthetische 6 Stück, Gegenbuchungen 2 und 1, gleicher wiedergeöffneter Restwareneingang mit 3 Stück, Projektreservierung, keine Rechnung, unveränderte Originalbewegung, unzulässige Rolle und Mengen). Diese native Regression ist noch nicht ausgeführt; erfolgreiche isolierte Tests sind kein Buchungsnachweis.

Odoo.sh: Chromium gestartet; Navigation der vorgegebenen Branch-URL ERR_BLOCKED_BY_ADMINISTRATOR, DNS in der lokalen Umgebung nicht verfügbar. Kein authentifizierter Zugang, keine Build-ID, keine Installations-/Serverprotokolle, keine Enterprise-/GUI-Abnahme. GitHub-API verfügbar; lokaler isolierter dateibasierter Arbeitsstand am verifizierten SHA. Keine Produktivdaten berührt.

Nächste Schritte: neue CI einschließlich nativer Korrekturregression prüfen, ggf. Fehler beheben; echte GUI-/Rollenabnahme. Projektbezogene Mehrfachallokation/Bestellaggregation und revisionsübergreifende Nachtragsabrechnung weiterhin offen. Keine vollständige Abnahme.
