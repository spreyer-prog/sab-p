# Direkte Retouren-Bestellposition aus belegter Herkunft – 19.0.5.178.180

18.12.2026, ausschließlich Entwicklungsbranch `agent/leitfaden-gesamtstand`.
Ausgangs-SHA `291d858e6eb6ab64e9ef816d46b13baad5984d32`. GitHub-API bestätigt Schnelltests
[50261833348](https://github.com/spreyer-prog/sab-p/actions/runs/50261833348)
und Community [50261833346](https://github.com/spreyer-prog/sab-p/actions/runs/50261833346)
completed/success. Gelesene Jobs: 155022189275 (1614 Python-Testfälle),
155022189499 (17/17 JavaScript), 155022189655 (407 native Tests ohne Fehler,
5 PostgreSQL-Tests, 2 Mindestbestandsproben PASS, tatsächliche Matrix-GUI einschließlich
Technikübergabe und dauerhafter Lieferantenzuordnung PASS). Separate Diagnosen
weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.
Keine Aussage zur Enterprise-Abnahme.

## Fehlerbild und operative Änderung

Der vorhandene Projekt-Retourenprüfer erlaubt eine fehlende direkte native
Bestellpositionsverknüpfung bei eindeutigem gebuchten Ursprung. Der native
Odoo-19-purchase_stock-Code `stock.move._action_synch_order` kann bei
fehlender Verknüpfung die erste Bestellposition mit gleichem Produkt wählen
statt der konkreten ursprünglichen Position. Bei mehreren Positionen mit
demselben Artikel (Projekt und freier Lagerbestand) ist das nicht eindeutig.
Die tatsächliche Buchungskette bindet jetzt die fehlende Verknüpfung einer
neuen direkten Lieferantenretoure an die bereits nachgewiesene ursprüngliche
Bestellposition, vor dem nativen Buchungsaufruf. Bei freiem Bestand sind die
vorhandene Herkunfts- und Lagerprüfung zusätzlich verpflichtend; die bisherige
Projektprüfung bleibt bestehen. Kein sudo für diesen neuen Schreibschritt,
keine Änderung vorhandener Links oder abgeschlossener Bewegungen.
Normale native Odoo-Retouren bleiben unverändert.

## Prüfungen

Isolierter SHA-basierter Arbeitsstand: tatsächlicher Ausgangsmodellblob
96fcab5a4237a7e4736761d72732a91c0d276395. Sieben synthetische
Finalizer-Prüfungen: vier scheitern auf dem Ausgang, alle sieben bestehen
auf dem Kandidaten; Python-Syntax erfolgreich. Kandidatenmodellblob
46b5a0199400c7fa8431e9bf495d36c783417104, Testblob
208a37c8a6cc47834f7a6956e2c67518d38dcc26 identisch mit lokal geprüften Dateien.
Der isolierte native Fallback ist ein Testdouble, kein echtes Odoo.
Zwei vorhandene echte Odoo-Regressionen ergänzt: fehlender Direktlink an
neuer Projektrückgabe und freier Lagerretoure bei gleichzeitig vorhandener
Projektbestellposition für denselben Artikel. Tatsächliche native Ausführung
des Kandidaten steht zum Zeitpunkt dieses Commits noch aus.
Keine Behauptung, dass beliebige Gegenretouren nun buchbar sind.

## Umgebung und offene Abnahme

Chromium 144 tatsächlich gesteuert; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR.
Direkter Git-/Odoo.sh-DNS fehlgeschlagen, keine lokale Odoo-Laufzeit,
authentifizierte Enterprise-Sitzung, Build-ID oder install.log/odoo.log.
GitHub-API nutzbar. Offener Odoo.sh-PR 1 nicht bearbeitet; keine anderen
aktiven Schreibstände anhand der gelesenen Branch-/PR-Daten nachgewiesen.
Keine Produktivdaten, keine historischen Datenänderungen, kein Merge.
Dies ist eine operative Retouren-Korrektur, keine native Mehrfachallokation.
Bestellaggregation, revisionsübergreifende Nachtragsabrechnung und
Enterprise-Gesamtabnahme bleiben offen. Nächster Schritt: tatsächliche
Kandidaten-CI prüfen und den vollständigen mengenbezogenen Mehrfach-
Allokationspfad mit bedarfsspezifischen Bewegungen fertigstellen.
