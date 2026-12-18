# Manuelle NTG-Preisvorschau – 19.0.5.178.192

18.12.2026. Nur agent/leitfaden-gesamtstand. Ausgang: 2eb16042cef49adb7f1a3e900a3514f00da65314.

## Ausgangsnachweis
Schnelltests 50397064272 und Community 50397064278 completed/success.
Tatsächlich gelesene Logs: 1655 isolierte Python-Prüfungen (Workflow success);
JavaScript erfolgreich (u.a. 8 und 13 TAP-Tests ohne Fehler); 420 native
Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, 4 reale ORM-Sitzungsszenarien,
beide Mindestbestandsproben PASS, Materialmatrix-GUI und Lieferantenzuordnung
PASS. Native Aggregation weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und
KNOWN_FAIL_2_INSTEAD_OF_1. Keine vollständige Abnahme.

## Operative Änderung
Der bisherige manuelle Nachtragsdialog zeigte nur den Material-EK, nicht den
berechneten Netto-VK vor Anlage eines neuen Kalkulationsartikels.
Er erhält nun nach Bestätigung der Arbeitszeit eine aktuelle Einzel- und
Gesamtpreisvorschau. Die Berechnung verwendet eine ungespeicherte
Angebotsposition, die vorhandenen Projektfaktoren, den NTG-Faktor und
die vorhandene Preisrundung. Keine Preis- oder Stammdatenspeicherung bei Vorschau.
Die Anwendung berechnet nochmals serverseitig unter dem bestehenden
Savepoint und vergleicht den tatsächlich entstandenen NTG mit der Vorschau.
Bei Abweichung wird auch die Anlage des neuen Kalkulationsartikels
zurückgerollt. Bestehende Wiederöffnung bleibt idempotent.
Die Vorschau ist kein Nachweis einer Kundenbeauftragung oder einer
verbindlichen Abrechnungsgrundlage.

Lokal sechs isolierte Python-Tests des neuen Helfers (Testdoppel der
Preisberechnung, ungültige Werte, Nullzeit, Mengenexaktheit) und dessen
Syntaxprüfung erfolgreich. Die native bestehende manuelle NTG-Regression
ist um Vorschau, Änderung der Arbeitszeit, absichtliche Preisabweichung
mit vollständigem Rollback und Vergleich mit dem tatsächlich erzeugten
Preis ergänzt. Neue vollständige CI und native/GUI-Abnahme offen.
Keine Änderung historischer Bestellungen, Lagerbuchungen, Rechnungen
oder beauftragter Originalangebote.

## Umgebung
GitHub-API verfügbar. Git- und Odoo.sh-DNS im Container fehlgeschlagen,
Chromium 144 tatsächlich gestartet, Navigation ERR_BLOCKED_BY_ADMINISTRATOR.
Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs,
kein lokales Odoo/PostgreSQL. Offener PR nicht bearbeitet.
Keine Änderung an main, kein Merge, kein Force-Push.
Zentrale Bestellaggregation und revisionsübergreifende Abrechnungsgrundlage
bleiben offen; dieses Paket ändert weder die Bestellpositionsanzahl noch
die Abrechnungsfreigabe.
