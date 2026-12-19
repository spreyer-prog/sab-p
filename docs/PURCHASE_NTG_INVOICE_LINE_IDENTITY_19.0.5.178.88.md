# Nachtragsabrechnung: eindeutige native Rechnungspositionsherkunft – 19.0.5.178.88

Ausgang: `d971a9be0080b27f9f114b1a9d8018052090fb0c`, ausschließlich `agent/leitfaden-gesamtstand`.
GitHub-API verfügbar; direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen.
Chromium/Playwright lokal gestartet; Navigation zur Branchseite mit
ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine authentifizierte Sitzung,
Build-ID, Entwicklungs-URL oder Odoo.sh-Protokolle gelesen.
Kein lokales Odoo/PostgreSQL. Vorherige parallele Entwicklungsautomation
laut aktueller Aufgabenübersicht pausiert. SHA-basierter isolierter Kandidat.

## Ausgangsnachweise

[Schnelltests 49215318187](https://github.com/spreyer-prog/sab-p/actions/runs/49215318187)
und [Community 49215318213](https://github.com/spreyer-prog/sab-p/actions/runs/49215318213)
beide success. Gelesene Logs: 1078 Python-Tests (6 übersprungen),
354 native Odoo-Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS.
Die native Regression für freie Lagerzusätze wurde gestartet und der
Integrationslauf ist erfolgreich. Die getrennte Projektaggregationsprobe
meldet weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Keine vollständige fachliche
Abnahme. Kein Odoo.sh-Commitstatus auf Ausgangs-SHA gemeldet.

## Operative Änderung

Bei offenen technischen Nachträgen prüft der vorhandene native
Rechnungsbuchungseinstieg die Mengen der bereits gebuchten Rechnungen und
Gutschriften sowie der tatsächlich zur Buchung anstehenden Kundenrechnungen.
Bisher wurde eine Rechnungszeile mit mehreren nativen Verkaufspositionslinks
für jede Position mit ihrer gesamten Menge gezählt. Insbesondere eine
mehrdeutige Gutschrift konnte einen nicht belegten offenen Vertragsrest
erzeugen und damit die Schlussrechnungssperre umgehen. Außerdem wurde die
Prüfung beim ersten erkennbaren Teilrest abgebrochen, sodass weitere
mehrdeutige Zeilen nicht überprüft wurden.

Jetzt muss jede relevante Rechnungszeile genau einer tatsächlich geprüften
Vertragsposition zugeordnet sein. Bei nicht eindeutiger Zuordnung wird die
Buchung mit konkretem Klärungshinweis abgewiesen. Alle positiven
Vertragspositionen werden geprüft, auch wenn bereits ein offener Teilrest
feststeht. Eindeutige Teilrechnungen bleiben zulässig, unbeteiligte
Rechnungsentwürfe sowie noch nicht gebuchte Gutschriften bleiben aus der
Mengenentscheidung ausgeschlossen. Keine neue Vertragsgrundlage, keine
automatische Rechnung, keine Änderung an historischen Rechnungen. Eine
mehrdeutige historische Herkunft darf nur kaufmännisch über nachvollziehbare
Standardkorrekturprozesse geklärt werden; kein direktes Umschreiben.

## Prüfungen

13 lokale isolierte Python-Prüfungen der beiden tatsächlich geänderten
Methodenkörper erfolgreich; vier Assertions scheitern auf dem Ausgangscode.
Die bestehende isolierte Testdatei wird um fünf Fälle erweitert. Die native
Regression prüft zusätzlich eine echte mehrdeutige Entwurfszuordnung,
abgewiesene Buchung, danach eindeutig aufgeteilte Teilrechnung und weiterhin
gesperrte Schlussrechnung. Native Kandidaten-CI und GUI/Odoo.sh noch offen.
Keine Behauptung, dass bereits historische Rechnungen falsch sind.

## Offen

Dokumentierte, genehmigte NTG sind weiterhin nicht operativ fakturierbar.
Verbindliche Abrechnungsbasis mit revisionsübergreifender Anrechnung,
projektbezogene 7→3-Aggregation und Kundenlieferscheine bleiben offen.
Keine Änderung an main, kein Merge, keine Produktivdaten.
