# SAB-P 19.0.5.178.241 – CI-Korrektur Gutschriften

Ausgang `7b6a6852391c7655d2757d3320466f1cb4292916`, ausschließlich `agent/leitfaden-gesamtstand`. Modulversion unverändert; keine Änderung der Geschäftslogik.

## Tatsächlich geprüft

[Schnelltests 50764675785](https://github.com/spreyer-prog/sab-p/actions/runs/50764675785): 1996 Python-Tests, sieben Errors. Job 156652333832: NameError _quantity_exceeds in der AST-Auswahl des isolierten Gutschriftentests; JS-Job success. [Community 50764675674](https://github.com/spreyer-prog/sab-p/actions/runs/50764675674): success; gelesener Job 156652333687 meldet 0 failed, 0 errors of 444 Tests, acht PostgreSQL-Tests, vier ORM-Szenarien, zwei Mindestbestandsprüfungen und Matrix-GUI einschließlich Lieferantenauswahl, Mengenänderung, Technikfreigabe und Einkaufsänderung bestanden. Separate Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1.

## Korrektur und lokale Regression

Die bisherige Testdatei lud die neu benötigte Original-Modellfunktion _quantity_exceeds nicht in den AST-Testkontext. Die Funktion wird jetzt aus derselben Modellquelle geladen, ohne produktiven Code zu ändern oder Assertions abzuschwächen. Zwei zusätzliche Tests für Gutschrift einer kompatiblen Verpackungseinheit (2,0008 Fünferpacks gegen 10 fakturierte Stück) und gemeinsam gebuchte Gutschriften (5,002 + 5,002 Stück gegen 10) prüfen die exakte Obergrenze auch bei Nettobetrag null. Einzelne zulässige Gutschriften bleiben möglich.

Lokaler isolierter Arbeitsstand: Originaltestdatei (Git-Blob 82f4ca452546edc4a97f152a262f972cda159e4c) und fünf tatsächliche Modulfunktionen (6091 Zeichen, FNV-1a 6d457903) aus Ausgangs-SHA abgeglichen. Ausgang 14 Tests, 7 Errors reproduziert; korrigierter Test 14/14; erweiterter Test 16/16, Syntax erfolgreich. Kontrollierter Rücktausch allein des Vergleichsausdrucks auf kommerzielle UoM-Rundung: beide neuen Tests schlagen erwartungsgemäß fehl. Original-Modellfragment anschließend wiederhergestellt. Kandidatentest-Blob 4dd8e361d343a671a9837f3c06906dabfe4642eb. Keine lokale Odoo-Installation. Neue vollständige CI offen.

## Umgebung und Grenzen

GitHub-API verfügbar; direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144.0.7559.96 via Playwright gestartet; Browsernavigation zum erlaubten Entwicklungsbranch ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, keine Build-ID/Logs; Ausgangs-SHA ohne Commit-Status-Einträge. Offene PR 1 verweist auf den Entwicklungsbranch, keine PR-Aktion; externe parallele Arbeitsstände nicht vollständig überprüfbar. SHA-gebundene Kandidatenänderung und Ref-Aktualisierung nur mit erwarteter Ausgangs-SHA, ohne Force. Keine Produktivdaten oder historischen Buchungen verändert. Keine zusätzliche Automation.

Die Bestellaggregation und revisionsübergreifende Nachtragsabrechnung sind weiterhin nicht abgenommen. Dieses Paket korrigiert die rote CI, keine neue operative Geschäftsfunktion. Keine vollständige Abnahme.
