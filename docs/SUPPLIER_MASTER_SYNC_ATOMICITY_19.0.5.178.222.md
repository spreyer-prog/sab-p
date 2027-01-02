# Lieferantenstammdaten und native Synchronisierung – 19.0.5.178.222

Ausgang: `cbb72b35b0b5197e7316c69f557f30974f073626`, ausschließlich `agent/leitfaden-gesamtstand`.
Kein Merge, keine historischen Bestell-/Lageränderungen und keine Produktivdaten.

## Operative Korrektur

Die bisherigen create/write-Einstiege von sab.supplier und sab.supplier.product
schreiben zuerst in SAB-P und synchronisieren anschließend res.partner bzw.
product.supplierinfo. Wenn ein Aufrufer eine nachgelagerte Ausnahme abfängt,
fehlte bisher an diesen Einstiegen die gemeinsame Rollback-Grenze. Das kann
insbesondere bei einem Mehrfachsatz die SAB-Stammdaten und native Preislisten
auseinanderlaufen lassen. Die vier vorhandenen Methoden erhalten je einen
Savepoint für die synchronisierende Operation. Unbeobachtete Felder und die
bestehenden internen Skip-Kontexte behalten den bisherigen Ablauf. Keine neue
Synchronisierung, keine Rechteerweiterung oder automatische Stammdatenkorrektur.

## Nachweise und Grenzen

* Ausgangs-CI: [Schnelltests 50599320801](https://github.com/spreyer-prog/sab-p/actions/runs/50599320801)
  und [Community 50599320789](https://github.com/spreyer-prog/sab-p/actions/runs/50599320789)
  completed/success. Gelesene Logs: 1871 isolierte Python-Prüfungen, JS-Jobs
  erfolgreich, 430 reguläre native Tests ohne Fehler, 8 PostgreSQL-Tests,
  vier reale ORM-Parallelszenarien, beide Mindestbestandsproben und
  Matrix-GUI einschließlich direkter Änderungen erfolgreich.
* Neue lokale isolierte Prüfung: vier Testmethoden, je beide Modellklassen.
  Ausgang vier fehlgeschlagene Subtests, Kandidat alle vier Methoden erfolgreich.
  Tatsächliche vier Methodenkörper mit synthetischen Transaktionsdoppeln
  geprüft; keine lokale Odoo-Laufzeit. Syntaxprüfung der Kandidatenfragmente
  einschließlich neuer nativer Regression erfolgreich.
* Native Regression im bestehenden CI-Ziel TestSabStandardPurchaseSelectionAndSupplierChoice:
  echte Lieferanten-/Artikelanlage und -änderung, absichtliche Ausnahme nach
  nativer Synchronisierung, ohne äußeren Savepoint des Aufrufers; Rückrollprüfung
  in beiden Modellpaaren. Kandidaten-CI muss diesen Test noch ausführen.
* Odoo.sh: Chromium 144 tatsächlich gestartet, Navigation ERR_BLOCKED_BY_ADMINISTRATOR;
  direkter Git-/Odoo.sh-DNS fehlgeschlagen. Kein authentifizierter Browser,
  keine aktuelle Build-ID, kein install.log/odoo.log. GitHub-API verfügbar,
  Ausgangscommit ohne kombinierte Statuseinträge.

## Offen

Die separaten nativen Aggregationsdiagnosen sind ausdrücklich weiterhin
KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Die persistente
Einzelzuordnung, reciprocal links und Lagerbewegungszuordnung sind auf einen
Bedarf pro Bestellposition ausgelegt; dieses Paket ändert das nicht. Die
operative Mehrfachallokation, revisionsübergreifende Abrechnung und
Enterprise-/Rollenabnahme bleiben offen. Keine vollständige Freigabe.
