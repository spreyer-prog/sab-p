# 12.12.2026 – 19.0.5.178.39: Lieferantenartikel vor nativer Bestellerzeugung prüfen

Ausgangs-SHA ff601ef5a138f3e07937a5ac04d9c653f942315a; ausschließlich agent/leitfaden-gesamtstand. GitHub-Zugriff bestätigt, isolierter SHA-basierter Kandidat. Direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen; Chromium/Playwright tatsächlich gestartet, Branch-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Anmeldung, Build-ID oder Logs. Die frühere parallele Entwicklungsautomation ist laut aktueller Abfrage pausiert. Bestehender PR nicht bearbeitet; kein Merge, keine historischen oder Produktivdaten geändert.

## Ausgangsnachweis

Schnelltests 48922230059 und Community 48922230131 abgeschlossen/success. Gelesene tatsächliche Logs: 702 Python-Tests (2 übersprungen), 310 native Odoo-Tests ohne Fehler, 5 PostgreSQL-Paralleltests, beide strikten Mindestbestandsproben PASS. Der separate 7→3-Aggregationstest ist weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Kombinierte Commit-Statusliste leer; kein Odoo.sh-Nachweis.

## Operative Korrektur – Punkt 2, Lieferantenartikelnummern

Die interaktive Lieferantenauswahl filtert aktive, gültige und produktgenaue Lieferantenartikel. Die unmittelbar bestellerzeugende Methode prüfte bisher nur das Vorhandensein eines Lieferanten mit Kontakt. Eine zwischenzeitlich deaktivierte, abgelaufene, noch nicht gültige oder einem anderen Produkt zugeordnete Auswahl konnte daher in den direkten Bestellerzeugungsweg gelangen. Neu: serverseitige vollständige Prüfung aller ausgewählten Anforderungen vor Mindestbestandsplanung, Lieferantensynchronisation und Bestellentwurf. Verbindlich gewählte Lieferantenartikelnummer bleibt unverändert (einschließlich führender Nullen); keine willkürliche Korrektur realer Artikelnummern. Beide vorhandenen nativen Erzeugungsimplementierungen verwenden dieselbe Artikelbeschreibung, ohne geerbten Partner-/Seller-Kontext, mit expliziter Nummer des tatsächlich zugeordneten SAB-P-Lieferantenartikels. Keine internen Verteilerdaten im Text. Keine Änderung der Mengen-/Buchungslogik, keine Rechteerweiterung.

## Prüfungen

Acht lokale isolierte Prüfungen der kopierten neuen tatsächlichen Funktionskörper erfolgreich; Syntaxprüfung der lokalen Ausschnitte und des Testharness erfolgreich. Neue native Regressionen im bestehenden Auswahl-Testmodul: inaktiver/abgelaufener/zukünftiger/falsch zugeordneter Artikel verhindert gesamten Bestellvorgang, danach gültige Bestellung unverändert; abweichender Kontext eines anderen Lieferanten darf keinen fremden Code erzeugen. Vorhandener expliziter Lieferantenauswahltest erweitert. Die dynamische CI-Auswahl erfasst beide neuen Methoden. Native CI, Odoo.sh und GUI des neuen Commits noch offen. Keine vollständige lokale Odoo-/PostgreSQL-Laufzeit. Der tatsächliche Datensatz P00128 wurde nicht gelesen; keine Behauptung über die Ursache seiner angezeigten Nummern.

## Grenzen

Die native 7→3-Mehrfachallokation ist nicht Teil dieser Korrektur; sie darf nicht einfach durch Zusammenlegen von Zeilen unter dem bestehenden einzelnen Anforderungslink umgesetzt werden. Weitere Arbeit: durchgängige mengenbezogene Zuordnungen in Bestellerzeugung, Empfang, Retoure, Kommissionierung und Fakturierung, dann operative Aggregation. Kundenlieferschein, Punkt 13 und vollständige Abnahme offen.

## Nachtrag 19.0.5.178.40 – tatsächlicher Schnelltestfehler korrigiert

Schnelltest 48927736161 auf 698eee89c998e6230fa1b452bf1204a10c5bd4b3: 710 Tests, 3 Errors, 2 übersprungen; JavaScript erfolgreich. Gelesener Job 150482233226: Die alte isolierte Beschreibungstest-Harness führte nach der Auslagerung die reale neue Methode über einen Stub ohne diese Methode aus (AttributeError). Der Test lädt und bindet nun den tatsächlichen Methodenkörper, führt weiter den operativen Laufzeit-Ausschnitt aus und behält alle drei unveränderten Erwartungswerte, insbesondere keine erfundene Nummer und führende Nullen. Der Beschreibungshilfsweg gibt bei fehlender Nummer defensiv nur den Produkttext zurück; die operative Bestellvorprüfung verweigert fehlende Nummern unverändert. Acht neue und drei bisherige isolierte lokale Prüfungen der kopierten tatsächlichen Methodenkörper/Testharness erfolgreich, Syntax der Ausschnitte erfolgreich. Community 48927736153 der Ausgangs-SHA war zum Korrekturzeitpunkt noch in Arbeit; neue CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung.
