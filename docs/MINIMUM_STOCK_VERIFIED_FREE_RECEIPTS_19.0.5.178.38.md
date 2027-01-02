# 12.12.2026 – 19.0.5.178.38: Abgeglichene Vollzugänge und freier Überschuss

Ausgangs-SHA ad2b9a1f1e57ea722cfaa1ab0a9094c2d4ea3dd5; ausschließlich agent/leitfaden-gesamtstand. Isolierter SHA-basierter Kandidat, kein direkter Git-Checkout. Kein Merge, keine Migration, keine historischen oder Produktivdaten verändert. Die frühere parallele Entwicklungsautomation ist laut aktueller Abfrage deaktiviert; kein konkurrierender Schreibstand am geprüften HEAD festgestellt.

## Ausgangsnachweis

GitHub Schnelltests 48915516327 und Community 48915516341 abgeschlossen/success. Gelesener Community-Job 150441389384: 0 failed, 0 error(s) of 306 tests, darunter der neue reservierte Teilzugang; fünf PostgreSQL-Paralleltests, beide verpflichtenden Mindestbestandsproben PASS. Die gesonderte Aggregationsprobe ist weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Kombinierte Commit-Statusliste leer; kein Odoo.sh-Nachweis.

## Operative Änderung

Vollständig gelieferte native Bestellpositionen mit vollständig erfülltem Projektbedarf werden in die vollständige Historienprüfung einbezogen. Nur tatsächliche offene native Bewegungen zählen als künftiger Zugang. Abgeglichene physische Zugänge minus sämtliche belegte SAB-P-Projektreservierungen ergeben den freien Bestand; native Quants, Journalidentitäten, Anforderungen und die SAB-P-Verfügbarkeitsanzeige müssen übereinstimmen. Bei verbleibendem ungedecktem Bedarf ohne ausdrückliche Deckung wird freier Bestand nicht eigenmächtig disponiert. Die bestätigte Projektfehlmenge bleibt unverändert; nur der gemeinsame optionale Auffüllrest wird reduziert. Stale Mindestbestandsvorschläge, die auf null fallen, dürfen keine native Nullmengenposition oder Bestellung erzeugen. Bei ausschließlich Nullmengen wird verständlich abgebrochen, damit der Anwender aktualisieren kann.

Beispiele (synthetisch): Bedarf A 6, B 4, Mindestbestand 5. A erhält 11 vollständig: 6 reserviert, 5 frei, B bestellt 4 statt 9. A erhält 8 von 11: 6 reserviert, 2 frei, 3 offen, B bestellt 4. A bestellt und erhält nur 6: alles reserviert, B bestellt 9. Bei frei verfügbarem Bestand und noch nicht zugeordneten übrigen Fehlmengen bleibt die Planung gesperrt. Manuelle Mengen werden nicht reduziert; keine automatische Lagerbuchung oder Reservierung aus dem Mindestbestandsplaner.

## Tests und Einschränkungen

Neun lokale isolierte Prüfungen der kopierten tatsächlichen Kandidaten-Funktionskörper und bestehenden Planerlogik in /tmp: erfolgreich; Python-Syntaxprüfung dieser Ausschnitte erfolgreich. Keine lokale vollständige ORM-/PostgreSQL-Laufzeit. Vier neue native Regressionen im bestehenden Testmodul, darunter vollständige Zugänge, Teilzugang mit freiem Überschuss, und stale Nullmengenvorschlag; neue CI nach Veröffentlichung prüfen. Bestehende strikte Mindestbestandsproben unverändert. Kein vollständiger GUI-/Rollen- oder Odoo.sh-Nachweis.

Chromium/Playwright tatsächlich gestartet; Navigation zur vorgegebenen Entwicklungsbranch-URL mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. DNS github.com/www.odoo.sh fehlgeschlagen, GitHub-API funktionsfähig. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Logs. Weiter offen: gebundene Retouren und Kommissionierung, nicht abgeglichene freie Alt-/Fremdbestände, native Reservierungsüberlappung, Mehrlager, vollständiger Transaktionsschutz, operative Mehrfachallokation/Bestellaggregation. Keine vollständige Abnahme.
