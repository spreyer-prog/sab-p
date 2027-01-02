# 19.0.5.178.384 – Originalmappe: bestätigte Artikelreferenz und physischer Schrank

Ausgang: `8b9bc2ea281abd90a87efc7e64b82353d28d2990`. Entwicklungsbranch `agent/leitfaden-gesamtstand`. PR #1 bleibt unangetastet.

## Operative Korrektur

* Der bestehende Download „Originalmappe (Excel)“ ermittelt bestätigte native Bestellpositionen für genau den ausgewählten Verteiler. Jede Zuordnung wird vor der Deduplizierung geprüft. Lieferanten-Art.-Nr. aus dem tatsächlichen Bestelltext statt nachträglich veränderbarer Stammdaten; fehlende eindeutige Referenz wird sichtbar gekennzeichnet.
* Gruppierte Bestellpositionen erscheinen je zugeordnetem Verteiler einmal, nicht mehrfach wegen einzelner Materialzuordnungen. Fremde/inkonsistente Zuordnungen oder nicht lesbare Quellen führen zur Ablehnung, nicht zu einem unbemerkt unvollständigen Export.
* Kommissionierblatt ohne eigene Schrankseriennummer verwendet den Typenschildbezug desselben physischen Schranks. Prüfstände werden weiterhin nur bei passendem Kopf, Seriennummer und abgeschlossenem Prüfstand übernommen; die neuesten relevanten Dokumente werden vollständig unter Benutzerleserechten geprüft.
* Keine Änderung des Vorlagensatzes, Druckgeometrien, Material-/Wertbuchungen, historischen Dokumente oder Protokollstände.

## Nachweise / Grenzen

Ausgangs-CI [52018272406](https://github.com/spreyer-prog/sab-p/actions/runs/52018272406) und [52018272551](https://github.com/spreyer-prog/sab-p/actions/runs/52018272551) completed/success. Gelesener nativer Job 160836372633: 557 reguläre Tests ohne Fehler, alle drei Aggregationsproben, beide Mindestbestandsfälle, vier ORM-Sessionszenarien, Community-Matrix- und Historien-GUI erfolgreich.

Neun lokale isolierte Python-Prüfungen des exakten neuen Methodenausschnitts bestanden (FNV-1a 4b1928b3): bestätigte Referenz statt Stammdaten, fehlende Referenz, Deduplizierung, unzulässige Zuordnung, Leserechte, fremde Firma, Seriennummer bei Kommissionierung und Ablehnungen. Native Regression für bestätigte Bestellung bei Stammdatenänderung sowie vorhandene Aggregations- und Seriennummernregression erweitert; noch nicht ausgeführt. Vollständiger ZIP-Export mit den tatsächlichen Originalvorlagen, Enterprise-GUI und Rollenabnahme offen.

GitHub-API verfügbar; direkter Checkout und Odoo.sh-DNS fehlgeschlagen, Chromium tatsächlich gestartet, Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Seite, Build-ID oder Logs, keine lokale Odoo-Runtime oder Subagenten. Hauptdokumente abgerufen; nicht sämtliche historischen Detailreferenzen einzeln ausgewertet. Externe lokale Arbeitsstände nicht einsehbar. Keine produktiven Daten, kein main, kein Merge.

Nächste operative Priorität: Fertigprodukteinlagerung mit gesicherter nativer Herstellkostenbewertung und interne Verbrauchsbestellungen ohne Projektbindung. Keine ungetestete Wertbuchung.
