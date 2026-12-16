# Native Lieferantenpreisidentität – 16.12.2026

Ausgang 7c88f60b58cd5e77e4dd4d417a83d27b13355de1, Modul 19.0.5.178.139; Kandidat 19.0.5.178.140. Ausschließlich agent/leitfaden-gesamtstand.

## Operative Korrektur

Die bisherige Synchronisierung prüft bei einem bereits verknüpften Preisdatensatz nur die Firma. Ein falscher Zeiger innerhalb derselben Firma kann deshalb eine Preiszeile eines anderen Lieferanten oder Produkts überschreiben. Eine Änderung der Lieferantenartikelnummer kann zudem auf einen bereits belegten nativen Schlüssel treffen. Neue Bestellvorschläge synchronisieren die Preiszeile vor der Anlage. Der native Pfad weist solche Konflikte jetzt ab, bevor er diese Zeile umschreibt. Eine eindeutige Nummernänderung derselben Quelle bleibt möglich. Explizit verknüpfte, exakte native Preiszeilen und separate Preisstaffeln bleiben verwendbar. Bei fehlendem oder globalem Zeiger werden mehrdeutige lokale Treffer nicht als auswählbar angeboten; bei fremdfirmenbezogenem Zeiger bleibt der eindeutige lokale Treffer erforderlich. Die Lieferantenauswahl prüft auch den exakten Produkt-, Kontakt- und Artikelnummernbezug des lokalen Zeigers. Keine automatische Reparatur oder Umbindung historischer Preiszeilen. Ein unpassender Lieferanten-/Produktwechsel am bereits verknüpften SAB-Stammartikel wird bewusst abgewiesen; Stammdatenkorrektur bzw. neue eindeutige Quelle erforderlich.

## Nachweise

Ausgangs-CI: Schnelltests 49758517993 und Community 49758517827 success. Tatsächlich gelesene Logs: 1393 Python-Tests (6 übersprungen), JS success, 384 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS. Native Aggregationsdiagnose: KNOWN_FAIL_7_INSTEAD_OF_3, vollständiger bisheriger Wareneingang-/Retouren-/Rechnungscheckpoint erreicht; kein Aggregationsnachweis.

Lokal 11 isolierte Prüfungen der rekonstruierten tatsächlichen Kandidatenmethoden mit synthetischen Testdoubles bestanden. Ausgangsverhalten reproduziert: falsche lokale Zeiger und belegte Zielnummer wurden nicht abgewehrt, die Lieferantenauswahl akzeptierte falsche lokale Zeiger. Weitere Kandidatentests schützen bewusst exakte Links und Preisstaffeln. Erweiterte vorhandene Testmodule und eine native Regression für reale Preiszeilen, Stammdatenänderung, falschen Zeiger, tatsächliche RFQ-Erzeugung und unveränderte Preiszeilen; vollständige Kandidaten-CI separat auswerten. Kein vollständiger lokaler Checkout oder Odoo.

## Grenzen

GitHub-API verfügbar; direkter Git- und Odoo.sh-DNS-Aufruf fehlgeschlagen. Chromium mit isoliertem Profil gestartet, nach 15 Sekunden ohne DOM beendet. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs; GitHub-Commitstatus leer. Frühere parallele Entwicklungsautomation pausiert vorgefunden, vorhandener PR #1 bleibt unangetastet. Keine Produktivdaten, keine historischen Bestellungen, kein Merge/Force-Push. Gleichzeitige externe Stammdatenänderungen nicht separat geprüft. Native Mehrfachallokation ist weiterhin offen, nicht durch diese Korrektur ersetzt.
