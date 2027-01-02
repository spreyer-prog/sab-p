# Native Lieferantenidentität und Bestelltext vor Freigabe und Versand – 19.0.5.178.54

Ausgang: `eb329816744d5a621abdc3af9ec59f9d99e8a337`, ausschließlich `agent/leitfaden-gesamtstand`. SHA-basierte isolierte Bearbeitung über GitHub; direkter Git-Checkout nicht möglich (DNS github.com). Keine parallelen Änderungen übernommen, keine Änderung an main, keine Produktivdaten.

## Operativer Befund und Korrektur

Die vorhandene Erzeugungsprüfung aus 178.39 prüft Lieferantenartikel und erzeugt den kanonischen Lieferantencode im nativen Bestelltext. Bei späterer Freigabe prüfte der Material-Guard jedoch nur Produkt und Mengeneinheit; die offene Versandprüfung prüfte die Artikel-Ampel, nicht die Herkunft des Lieferantencodes. Der Codebefund ist kein Nachweis eines tatsächlich fehlgeleiteten Kunden-/Lieferantenbelegs.

Der neue Guard revalidiert den gewählten Lieferantenartikel (Produkt, Aktivität, Gültigkeit, Nummer), vergleicht den tatsächlichen Bestellkontakt und eine vorhandene SAB-P-Lieferantenzuordnung mit dem Artikel. Im tatsächlich verwendeten nativen Bestelltext muss genau eine passende Zeile „Lieferanten-Art.-Nr.: …“ stehen. Abweichende, fehlende oder doppelte Zeilen werden abgewiesen. Keine automatische Änderung des Texts, kein Umschreiben einer versendeten Anfrage, kein automatisches Umhängen der Materialposition. Ein ungebundener Artikel oder eine Text-/Abschnittszeile wird durch diesen neuen Guard nicht klassifiziert.

Die Prüfung läuft in den vorhandenen Freigabe-/Bestätigungs- und offenen Versand-/Druckprüfpfaden nach den bestehenden Rechte- und Ampelprüfungen. Nur draft/sent/to approve; historische bestätigte, stornierte und gewöhnliche Odoo-Bestellungen bleiben von dieser neuen Prüfung unberührt. Bei älteren offenen Bestellvorschlägen ohne kanonischen Code muss der Einkauf die Bestellbeschreibung prüfen und korrigieren oder den Vorschlag nachvollziehbar ersetzen. Eine Stammdatenänderung wird nicht automatisch in einen bestehenden Beleg übernommen. Eine eigene Paralleltransaktionsprüfung für Lieferantenstammdaten ist noch nicht erfolgt.

## Nachweise

- Aktuell gelesene Ausgangs-Workflows [49006833320](https://github.com/spreyer-prog/sab-p/actions/runs/49006833320) und [49006833310](https://github.com/spreyer-prog/sab-p/actions/runs/49006833310): beide success. 841 von 844 Python-Prüfungen, drei übersprungen; 70 JavaScript-Prüfungen; 335 native Odoo-Tests ohne Fehler, fünf PostgreSQL-Tests, zwei Mindestbestandsproben ohne Fehler. Separate Aggregationsdiagnose: 7 statt 3 native Zeilen (weiterhin bekannter Fehler).
- Elf isolierte lokale Funktionsprüfungen des neuen Methodenkörpers mit ORM-Doubles erfolgreich; Syntax des isolierten Kandidaten geprüft. Zwei native Regressionen ergänzt (Lieferantenkopf und veralteter/abweichender Bestellcode, blockierter Versand-/Freigabeweg, Wiederherstellung, keine unbeabsichtigte Lagerbewegung). Sie gehören zur bestehenden verpflichtenden Community-Testklasse. Keine lokale Odoo-Runtime; neue native CI separat prüfen.
- Chromium/Playwright tatsächlich gestartet, aber Navigation zur aktuellen Odoo.sh-Branch-URL mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine authentifizierte Sitzung, Build-ID, Installations- oder Serverprotokolle gelesen. Ausgangs-Commitstatus enthält keine Odoo.sh-Statusmeldung.

## Abnahmegrenze

Keine native Mehrfachallokation oder Bestellaggregation, kein abgeschlossener Punkt 13. Der Guard ist eine konkrete Ergänzung zu Punkt 2/10; keine vollständige Abnahme. Bestehende bestätigte Bestellungen, Lager-/Rechnungsbuchungen und Kostenreferenzen unverändert. Nächster zentraler Entwicklungsschritt ist weiterhin das durchgängige Mehrfachallokationsmodell für echte native Bestellzeilen einschließlich aller abhängigen Lager-, Kosten- und Rechnungsabläufe. Die gesonderte Aggregationsprobe darf bis zur erfolgreichen Implementierung nicht als bestanden ausgegeben werden.


### CI-Nachbesserung im selben Lauf
Der erste veröffentlichte Stand f2567ab247f560f2a095587dc5326fca96179519 hatte einen Fehler in der isolierten Dispatch-Testattrappe (fehlende neue Methode _sab_check_bound_purchase_sources); Python-Syntax und JavaScript-Prüfungen waren erfolgreich. Die Attrappe wurde ergänzt, inklusive Regression für erneute Prüfung vor Versand/Druck und unveränderte Historie. Lokal wurden 18 gezielte isolierte Prüfungen (11 Materialquellen-, 7 Dispatch-Tests) erfolgreich ausgeführt. Modulversion unverändert; nur Tests und diese Dokumentation geändert. Native CI und Odoo.sh separat nachzuweisen.
