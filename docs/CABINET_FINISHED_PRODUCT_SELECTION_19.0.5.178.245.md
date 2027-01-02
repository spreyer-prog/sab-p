# Verteilerbezogene Fertigproduktauswahl im Lieferentwurf – 21.12.2026

Ausgang `32d31beddfb1ff2b07a2e206abf2e14c730e1032`, Modul 19.0.5.178.244. Entwicklungsbranch ausschließlich `agent/leitfaden-gesamtstand`.

## Befund und Korrektur

Der bestehende Lieferdialog filtert bisher allgemeine Fertigprodukte der Firma,
aber nicht die exakte Stückeinheit, tatsächliche Materialartikel des jeweiligen
Verteilers oder bereits durch aktive native Lieferbewegungen festgelegte
Fertigproduktidentität. Damit konnte der Benutzer unzulässige Produkte auswählen
und erst bei der Entwurfserstellung wurde er abgewiesen.

Die Produktliste wird nun je tatsächlich freigegebenem Verteiler des gewählten
verbindlichen Auftrags aus dem aktuellen Modell ermittelt. Stückeinheit, Firma,
aktiv, lagerfähig, nicht verfolgt, kein Gehäuse oder Bestandteil der zugehörigen
Stückliste. Sobald eine nicht stornierte Lieferbewegung das Produkt bindet,
ist ausschließlich dieses Produkt zulässig; widersprüchliche oder inzwischen
ungültige Bindungen führen nicht zu einer automatisch ersetzten Auswahl.
Keine Auswahl für abgeschlossene oder prüfbedürftige Verteiler. Verständlicher
Hinweis bei fehlendem oder ungültigem Fertigprodukt, Mengenfeld nur mit gültigem
Produkt bedienbar. Keine automatische Produktzuordnung für bisher ungebundene
Verteiler. Lesezugriffe nur im tatsächlichen Firmen-/Projekt-/Auftrags- und
Rollenbereich; die Produktsuche selbst verwendet keine Rechteerhöhung.

Die bereits vorhandene verbindliche Serverprüfung bei Entwurfserstellung
bleibt unverändert; die Auswahl ist kein Nachweis eines physischen Bestands.
Kein Eingriff in Freigabemengen, Buchungslogik, Reservierungen, Retouren,
Lieferscheindokumente, vorhandene Buchungen oder Produktivdaten.

## Prüfungen

Ausgangs-SHA: GitHub Schnelltests 50828257804 und Community 50828257844
abgeschlossen/success. Gelesene Logs: 2037 Python, 21 JS, 444 reguläre
native Tests ohne Fehler, 8 PostgreSQL-Paralleltests, 2 Mindestbestandsproben,
Matrix-GUI bestanden. Getrennte Diagnosen weiterhin
KNOWN_FAIL_7_INSTEAD_OF_3, KNOWN_FAIL_2_INSTEAD_OF_1 und
KNOWN_FAIL_MIXED_2_INSTEAD_OF_1. Keine Aggregationsabnahme.

13 isolierte lokale Prüfungen der drei Kandidatenmethoden mit synthetischen
Testdoppeln bestanden; Syntax dieser Methodenausschnitte und der isolierten
Testdatei geprüft. Native bestehende Regression ergänzt: zwei zulässige
Produkte, falsche Packeinheit, unfertiger und vollständig gebundener Verteiler,
verbindliches Produkt bei Teillieferung, Ausschluss anderer Produkte auch
bei direktem ORM-Schreiben, invalidierte Produktbindung nach Stammdatenänderung
und Wiederwahl nach storniertem Entwurf. Neue native CI und tatsächliche
Enterprise-/GUI-/Rollenabnahme noch offen.

GitHub verfügbar; direkter Checkout nicht möglich (DNS), kein lokales
Odoo/PostgreSQL. Chromium 144.0.7559.96 gestartet, Navigation zur angeforderten
Odoo.sh-Entwicklungsbranch-URL mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen.
Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log gelesen.
Ausgangs-Commitstatusliste leer. Offener PR #1 unangetastet, externe
Arbeitsverzeichnisse nicht einsehbar. Keine Produktivdaten.

## Grenzen

Die persistenten nativen Mehrfachallokationen für gemeinsame Bestellpositionen
und die revisionsübergreifende Nachtragsabrechnung bleiben offen. Dieses
unabhängige Bedienpaket aktiviert keinen ungetesteten Aggregations- oder
Buchungsumbau. Keine vollständige fachliche oder Enterprise-Abnahme.
