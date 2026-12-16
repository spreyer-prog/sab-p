# Native Lieferantenauswahl nach Firmenwechsel – 16.12.2026

Ausgang: 7b0390e0fa892ee482e9a2ba13fca2dfc34ab861, Modul 19.0.5.178.134.
Kandidat: 19.0.5.178.135, ausschließlich agent/leitfaden-gesamtstand.

## Tatsächlicher Fehler und Korrektur

GitHub-Schnelltests 49696399469: success. Community 49696399358:
failure. Gelesener Job 153082623790: 0 failed, 1 error(s) of 382 tests;
TestSabNativePurchaseCompanyScope.test_native_supplierinfo_keeps_company_price_rows,
KeyError: 'domain' beim Öffnen des nativen Bestellvorschlags.
Quellcodeprüfung: _candidates in sab_supplier_assignment_wizard.py
lehnt den SAB-Artikel nach Firmenwechsel allein wegen des zuletzt
synchronisierten fremden supplierinfo-Zeigers ab, auch wenn die exakte
eigene Preiszeile existiert. Die Bestellauswahl öffnet stattdessen den
Lieferantenzuordnungsdialog. Ein weiterer redundanter Zeiger-Guard in
_prepare_assignment verhindert die Wiederverwendung des bestehenden Artikels.

Die gemeinsame operative Kandidatenprüfung akzeptiert einen zuletzt fremden
Zeiger nur, wenn genau eine passende native Preiszeile im erlaubten
Zielunternehmen vorhanden und lesbar ist (exaktes Produkt, Kontakt,
Lieferantenartikelnummer und Firma). Kein fremder Preis wird gelesen,
keine fremde Preiszeile verschoben. Nur die Firmenidentität des letzten
Zeigers wird mit sudo geprüft; Suche der lokalen Zeile ohne sudo.
Unzulässige Zielfirma, fremde Produkte/Kontakte, fehlende oder
mehrdeutige lokale Treffer bei fremdem Zeiger und ungültige Einheiten,
Gültigkeitsdaten oder Artikelnummern bleiben gesperrt.
Die Lieferantenzuordnung verwendet denselben Kandidatenentscheid.
Die bestehende Synchronisierung .134 bleibt unverändert.

## Prüfungen und Grenzen

Acht lokale isolierte Tests mit rekonstruierten tatsächlichen
Methodenrümpfen: Kandidat 8/8, Ausgang 2 Failures. Syntaxprüfung
der rekonstruierten Methoden und isolierten Testdatei bestanden.
Der zuvor rote native Test bleibt in CI aktiv; zusätzliche Assertions
prüfen die Kandidatenauswahl vor der RFQ-Erzeugung und unveränderte
Preiszeilen. Neue native CI, Rollen-/GUI-Abnahme und Odoo.sh offen.
Keine vollständige lokale Odoo-Laufzeit. Kein direkter Git-Checkout;
isolierter Arbeitsstand aus dem exakten Remote-Commit via GitHub-API.
Direkter Git- und Odoo.sh-DNS-Aufruf fehlgeschlagen; Chromium mit neuem
Profil gestartet, nach 12 Sekunden ohne DOM beendet. Kein bestehendes
Browserprofil im geprüften Standardpfad, kein authentifizierter Zugang,
keine aktuelle Build-ID und keine Enterprise-Logs.

Keine historische oder produktive Datenänderung, kein Merge/Force-Push.
Keine neue Firmenpreislogik oder Umrechnung; der globale SAB-Artikel bleibt
bestehen. Der Fall mehrerer lokaler Preisstaffeln ist weiterhin kein
automatisch auflösbarer Fall. Bestellaggregation (zuletzt 7 statt 3)
und revisionsübergreifende Abrechnung bleiben offen. Kein vollständiger
Abnahmenachweis. Nächster Schritt: tatsächliche native Regression prüfen,
danach gemeinsame mengenbezogene Mehrfachallokation.
