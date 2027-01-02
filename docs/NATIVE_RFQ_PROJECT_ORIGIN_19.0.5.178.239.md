# Native Bestellherkunft bei gemischten Projekten – 21.12.2026

Ausgang: `21ff40445de6c3a88335ffe7b230601924b26514`, Modul 19.0.5.178.238, ausschließlich agent/leitfaden-gesamtstand.

## Operative Korrektur

Bei einer Lieferantenbestellung aus mehreren Projekten hat die alte aktive
Bestellerzeugung den Ersatz durch Projektnamen nur dann angewendet, wenn
überhaupt keine Projektnummer vorhanden war. Ein Altprojekt ohne Nummer
fehlte folglich in origin, sobald ein anderes Projekt eine Nummer hatte.
Der Fehler ist im Quellcode und mit einem synthetischen gemischten Beispiel
reproduziert. Die interne Projekt-M2M war davon nicht betroffen.

Beide bestehenden RFQ-Erzeugungspfade verwenden jetzt dieselbe
projektbezogene Herkunftsauflösung: Projektnummer, andernfalls Anzeigename
des jeweiligen Projekts, ohne leere oder doppelte Einträge. Nur neue
Bestellentwürfe; keine Änderung von bestehenden Dokumenten, Bestellmengen,
Zuordnungsidentitäten, Kosten, Lagerbewegungen oder Lieferantentexten.

## Nachweise und Grenzen

* Ausgangs-CI 50731263483 und 50731263498 abgeschlossen/success; tatsächliche
  Logs: 1979 Python-Tests, 21 JS, 443 reguläre native Tests ohne Fehler,
  8 PostgreSQL-Tests, beide Mindestbestandsproben PASS, Matrix-GUI PASS.
* Getrennte Diagnosen weiterhin KNOWN_FAIL 7 statt 3 und 2 statt 1.
* Lokale isolierte Prüfung des tatsächlichen neuen Methodenkörpers mit
  synthetischen Testdoppeln: 6/6 PASS; Ausgangslogik verliert das Altprojekt
  beim gemischten Beispiel. Keine lokale Odoo-Laufzeit.
* Neue native Regression in TestSabSharedMinimumStock erzeugt zwei frische
  Projekte und simuliert bei exakt einem synthetischen Projekt die fehlende
  Altprojektnummer innerhalb der zurückgerollten CI-Testtransaktion.
  Die tatsächliche neue Bestellung muss beide Herkünfte und beide
  vorhandenen Bedarfslinks behalten. Keine Änderung realer Datensätze.
* Kandidaten-CI und Enterprise-Abnahme offen. Chromium 144 startbar,
  Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; direkter Git-Zugang
  DNS-Fehler, GitHub-API verfügbar. Kein Odoo.sh-Build-/Lognachweis.
* Keine operative Mehrfachaggregation: Der vorhandene persistierte
  Singleton-Adapter und sämtliche Wareneingangs-/Retouren-/Abrechnungspfade
  erfordern einen koordinierten Strukturumbau. Keine riskante Teilaktivierung
  in der Lager- oder Bestellmengenlogik ohne geprüften Gesamtpfad.

