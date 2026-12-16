# Native Lieferantenpreiszeilen: Firmenabgrenzung – 16.12.2026

Ausgang: `3ef10e2038e80fae32cb5f88f8495af265dc8c58`, Modul 19.0.5.178.133.
Kandidat: 19.0.5.178.134 ausschließlich im Entwicklungsbranch.

## Reproduzierter Fehler

Die native Lieferantenpreissynchronisierung in
`sab_odoo_purchase_bridge_runtime.py` verwendet eine globale
SAB-Lieferantenartikelverknüpfung. Bei Wechsel der aktiven Firma konnte der
verknüpfte native `product.supplierinfo`-Datensatz mitsamt Firma, Währung
und Preisen überschrieben werden. Die bisherige Suche mit limit=1 wählte
bei fehlendem Link beliebig eine passende native Preiszeile aus.

## Korrektur

Vor dem Schreiben wird die Firma des verknüpften nativen Preisdatensatzes
mit der aktiven Zielfirma verglichen. Fremde und globale Zeilen sind kein
Schreibziel. Suche nach Lieferant, exaktem Produkt, Lieferantenartikelnummer
und aktiver Firma. Ein eindeutiger Treffer wird wiederverwendet, kein
Treffer erzeugt wie bisher eine native Zeile; mehrere Treffer ohne gültigen
Firmenlink werden mit verständlicher Fehlermeldung abgewiesen.
Eine vorhandene firmenrichtige Verknüpfung bleibt für normale Stammdatenänderungen
verwendbar. Dies gilt im tatsächlichen nativen Bestellvorschlagsablauf sowie
bei der vorhandenen Lieferantenartikelsynchronisierung.

## Prüfungen

Ausgangs-CI: Schnelltests 49687389796 und Community 49687389833 erfolgreich.
Tatsächliche Logs: 1354 isolierte Python-Tests, 6 übersprungen, 381 native
Odoo-Tests, 5 PostgreSQL-Paralleltests, 2 Mindestbestandsprüfungen erfolgreich.
Die separate native Projektaggregation ist weiterhin nachweislich fehlerhaft
(7 statt 3). Der grüne Workflow ist kein Beweis dieser Geschäftsregel.

Lokal: sechs isolierte Tests mit dem tatsächlichen rekonstruierten
Methodenrumpf und synthetischen Datensätzen. Ausgang vier Failures,
Kandidat alle sechs erfolgreich. Syntaxprüfung der lokalen Testdatei
und des rekonstruierten Methodenkörpers erfolgreich.
Neue native Regression in test_native_purchase_company_scope.py:
Firmenwechsel A -> B, echte RFQ-Erzeugung wieder in A, beide nativen
Preiszeilen und Bestellmenge, Preis, Artikelnummer und Bedarf prüfen.
Neue native Integration und Odoo.sh/GUI noch offen.

## Grenzen

Kein vollständiger Git-Checkout und keine lokale Odoo-Laufzeit;
isolierter Arbeitsstand aus dem exakten Remote-Commit via GitHub-API.
Direkter Git- und Odoo.sh-DNS-Aufruf gescheitert. Chromium-Start mit
frischem Profil nach 12 Sekunden ohne DOM beendet. Keine authentifizierte
Odoo.sh-Sitzung, Build-ID oder gelesenen Enterprise-Logs.
Keine neue Datenmigration, keine Korrektur vorhandener Preiszeilen oder
historischer Bestellungen, keine Änderung an Produktivdaten.
Der alte SAB-Link bezeichnet weiterhin die zuletzt synchronisierte native
Zeile; unterschiedliche vertragliche Preise und Währungsumrechnungen je
Firma sind keine neue Funktion dieses Pakets. Gleichzeitige externe
Änderungen an nativen Preislisten wurden nicht separat getestet.
Keine vollständige operative Projektaggregation, keine Freigabe zur
Produktivsetzung, kein Merge auf main.

Nächster Schwerpunkt bleibt die native Projekt-Mehrfachallokation:
Bestellzeilenerzeugung, native Lagerbewegungen je Bedarf, Retouren,
Bestell-/Empfangsmengen je Bedarf und sämtliche Freigabegrenzen gemeinsam
prüfen; Einzelidentitätsprüfung nicht einfach ausschalten.
