# Native Vertragspositionssperre – 19.12.2026

Ausgang: `0beb0c46872270df4d8460a8766d341251eb0aac`, Modul 19.0.5.178.196, ausschließlich `agent/leitfaden-gesamtstand`.

## Befund und Korrektur

Die native Angebotspositionssperre wertete bislang einen vom Aufrufer frei übergebbaren Kontextschlüssel `sab_offer_release_write` als Freigabe zur Anlage, Änderung und Löschung. Auch die über normale ORM-Defaults aufgelöste Auftragsidentität wurde nicht vollständig geprüft. Die isolierte Reproduktion mit dem exakt abgeglichenen bisherigen Klassenrumpf bestätigt acht fehlgeschlagene Assertions/Subtests.

Native `sale.order.line` schützt jetzt freigegebene SAB-P-Vertragspositionen unabhängig vom öffentlichen Kontextschlüssel. Effektive Auftragsdefaults werden vor der Prüfung aufgelöst. Die Kalkulationsherkunft (generierte Zeile und Quellposition) wird ebenfalls geschützt. Nur die bereits vorhandenen privaten transaktions- und identitätsgebundenen Odoo-Abschlagsscopes bleiben zulässig. Keine Änderung an normalen nicht freigegebenen/nicht SAB-P Aufträgen, keine Migration, keine historischen Datenänderungen, keine neuen Rechte. Die internen Release-Kontexte der Angebotskopf- und Kalkulationsmodelle sind nicht Gegenstand dieses Pakets; dort ist eine gesonderte Prüfung des öffentlichen Kontextschlüssels erforderlich.

## Nachweise

- Ausgangs-CI [Schnelltests 50446340230](https://github.com/spreyer-prog/sab-p/actions/runs/50446340230) und [Community 50446340221](https://github.com/spreyer-prog/sab-p/actions/runs/50446340221): completed/success. Gelesene tatsächliche Joblogs: 1684 Python-Tests, 21 JS-Tests, 420 native Odoo-Tests ohne Failures/Errors, 8 PostgreSQL-Tests, 2 Mindestbestandsprüfungen erfolgreich. Separate Aggregationsdiagnosen weiterhin KNOWN_FAIL 7 statt 3 sowie 2 statt 1.
- Lokal: identischer Klassenrumpf per FNV-Abgleich, rekonstruierte Helfer, isolierte ORM-Doubles; 9 Tests, Ausgang 8 fehlgeschlagene Assertions/Subtests, Kandidat 9/9 erfolgreich. Syntax des lokalen Modellausschnitts geprüft. Kein vollständiger lokaler Checkout oder Odoo/PostgreSQL.
- Bestehende native Rechnungs-/Abschlagsregression erweitert: direkter Aufruferkontext, Preis/Herkunft, Anlage per explizitem und Default-Auftrag, Löschung sowie nativer Entwurfsabschlag mit Entfernung nur verwaister technischer Zeilen. Neue native CI muss diese Fälle erst ausführen. Kein Eingriff in echte Belege.
- Direkter Git-DNS fehlgeschlagen; Chromium 144 gestartet, Odoo.sh-Navigation nach 12 Sekunden ohne DOM beendet; kein authentifizierter Browser, Build oder Protokollnachweis. PR #1 unangetastet.

## Offene Abnahme

Keine native Mehrfachallokation oder revisionsübergreifende vollständige Abrechnung umgesetzt. Bestellaggregation bleibt das vorrangige operative Problem. Kein Merge/Force-Push/Produktivzugriff. Keine vollständige Abnahme.
