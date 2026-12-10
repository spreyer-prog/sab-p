# Native Bestellvorschläge – Firmenabgrenzung, 10.12.2026

Ausgangs-SHA `ad1ddf4458c8ca708ac877e446a22cb887849ed3`, ausschließlich
`agent/leitfaden-gesamtstand`, Patch `19.0.5.177.2`.

## Operative Korrektur

Der native RFQ-Weg gruppiert die ausgewählten Bedarfe nach Lieferant.
In den bisher gelesenen SAB-P-Methoden wird die Zugehörigkeit sämtlicher
ausgewählter Kundenaufträge zur aktuellen Einkaufsfirma nicht ausdrücklich
geprüft; die Bestellfirma wird bei create nicht vorgegeben. Ein Benutzer
mit mehreren aktiven Unternehmen kann deshalb einen widersprüchlichen
Bestellkontext erzeugen. Das ist ein Quellcodebefund, kein reproduzierter
Odoo-Laufzeitfehler des Ausgangsstands.

Die neue Prüfung wird nach Auswahl der tatsächlich bestellbaren Positionen
in beiden Einstiegspfaden ausgeführt (Lieferantenauswahl und direkte native
Erzeugung), vor Lieferanten-/Bestelländerungen. Sie verwendet den bestehenden
rollenbegrenzten Zugriff auf den Kundenauftrag der lesbaren Stückliste.
Eine abweichende aktive Firma oder widersprüchliche Kontextvorgabe wird
mit verständlicher Fehlermeldung abgewiesen. Die Bestellfirma wird beim
Anlegen des Entwurfs ausdrücklich gesetzt. Mehrere Projekte derselben
aktiven Firma bleiben zulässig. Keine zusätzliche Technikfreigabe.
Die Prüfung teilt gemischte Firmenselektionen bewusst nicht automatisch
in mehrere Bestellungen auf. Der Einkauf wählt die Firma ausdrücklich.
Keine neue allgemeine Schreibsperre für alle Odoo-Bestellmodelle; native
Direktänderungen, separate Lagerwahl und spätere Firmenwechsel bleiben
eigene Abnahmepunkte. Keine Änderung der Mengenlogik, der Originalkosten
oder historischer Bestell- und Lagerdaten.

## Prüfungen

Beide Workflows der Ausgangs-SHA sind abgeschlossen/success:
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48490311098),
[Community](https://github.com/spreyer-prog/sab-p/actions/runs/48490311177).
Gelesene Joblogs: 502 isolierte Python-Tests, 256 reguläre Community-Tests
(alle 256 Zielmethoden gestartet, 0 Failures/Errors), fünf PostgreSQL-Tests.
Beide getrennten Mindestbestands-Solltests reproduzieren noch 20 statt 15 Stück;
der erfolgreiche CI-Workflow ist keine Fachabnahme dieser beiden Fälle.

Sechs isolierte Prüfungen des neuen Methodenkörpers mit Lesedoubles wurden
lokal ausgeführt (gleiche Firma, gemischte/abweichende Firma, fehlender
Auftrag, abweichende/gültige Kontextvorgabe). Syntax der isolierten Testdatei
und neuen nativen Testdatei erfolgreich. Zwei neue native Regressionen
prüfen falsche aktive Firma, falsche Kontextvorgabe, beide Einstiegspfade,
unveränderte Bedarfe/Bestellanzahl bei Ablehnung und erfolgreichen
Bestellentwurf mit korrekter Firma, Lagerfirma, Projektbindung und Menge.
Sie werden in die verpflichtende Community-Auswahl aufgenommen und sind
vor Veröffentlichung nicht lokal ausführbar. Erwartet: 258 reguläre
Zielmethoden; der getrennte Mindestbestandsprobeweg bleibt unverändert.

Keine lokale Odoo-/PostgreSQL-Laufzeit vorhanden. Der authentifizierte
Odoo.sh-Browser steht in diesem Lauf nicht zur Verfügung; der direkte
Netzwerkversuch scheitert an DNS-Auflösung. Der letzte übergebene direkte
Build 43715512 gehört zur Version 176, nicht zum neuen Commit.

Nächste Priorität: gemeinsame Mindestbestandsauffüllung mit verlässlichem
Firmen-/Lagerbezug, bereits zugesagten Zugängen und gemeinsamer
Transaktionssperre operativ umsetzen. Ohne aktuellen grünen Ausgangsbuild
kein risikoreicher Eingriff in Bestellmengen oder Buchungen. Neue GitHub-
und Odoo.sh-Ergebnisse separat anhand der veröffentlichten SHA prüfen.
