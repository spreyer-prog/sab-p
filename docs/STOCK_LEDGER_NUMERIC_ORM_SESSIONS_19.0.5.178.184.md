# Lagerjournal: numerische Integrität und native konkurrierende ORM-Buchungen – 19.0.5.178.184

18.12.2026. Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand. Ausgangs-SHA 8fdbcd8c65eac6c65cff8156050c9395857249f4.

## Live-Nachweis des Ausgangsstands

Schnelltests [50310279540](https://github.com/spreyer-prog/sab-p/actions/runs/50310279540) und Community [50310279560](https://github.com/spreyer-prog/sab-p/actions/runs/50310279560) completed/success. Gelesene tatsächliche Logs: 1.643 isolierte Python-Prüfungen; JavaScript-Jobs success; 414 reguläre native Odoo-Tests ohne Failures/Errors, 8 echte PostgreSQL-Tests, beide Mindestbestandsproben PASS. Echte Community-Matrix-GUI einschließlich Übergabe Technik und Einkauf sowie persistierter Lieferantenzuordnung erfolgreich. Separate Aggregationsproben weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine Abnahme dieser Funktionen.

## Operative Korrektur

Der Journalbuchungspfad verglich bisher Mengen und EK über normale Gleitkomma-Vergleiche. Nicht endliche Werte (NaN/Inf) umgehen einzelne Vergleiche; auch eine ungültige aggregierte Historie kann den verfügbaren Bestand oder Bewertungs-EK unbrauchbar machen. Jetzt endliche positive Menge, endlicher nichtnegativer effektiver EK und endlicher Bewegungswert vor der eigentlichen Erstellung, einschließlich EK aus Defaults. Die kumulierte Lagerhistorie muss vor der Buchung endliche Mengen und Werte liefern. Die abschließende native Constraint prüft dieselben Grenzen. Kein Umschreiben historischer Bewegungen; bei fehlerhafter Historie wird eine weitere Buchung abgewiesen. Bestehende mengenbezogene Sperren, Rollen, Savepoints und automatische Bewertung bei Entnahme bleiben erhalten.

Lokaler isolierter Test mit aus dem gelesenen Modell rekonstruiertem vollständigem Methodenkörper: sechs Testmethoden, Ausgang 27 fehlgeschlagene Subtests/Assertions und acht Fehler (darunter ungültige Werte bzw. Testdouble-Folgefehler); Kandidat 6/6 erfolgreich, Syntax des Methodenkörpers und des lokalen Testmoduls geprüft. Zusätzliche reguläre isolierte und native Regressionen ergänzt; volle Kandidaten-CI noch offen.

## Echte ORM-Konkurrenzprüfung

Die bisherigen acht PostgreSQL-Tests prüfen die Sperrtabellen, nicht die tatsächliche ORM-Buchung. Die bestehende Community-CI führt zusätzlich ein explizit nur auf der frischen internen Docker-Testdatenbank sab_ci zugelassenes Odoo-Shell-Skript mit zwei getrennten Transaktionen und zwei Lagerrollen ohne Systemadministratorrechte aus. Vier Szenarien: Reservierung gegen Reservierung, Reservierung gegen Entnahme, Freigabe gegen Freigabe je Projekt, gehaltene Sperre mit Rollback. Erwartet werden SQLSTATE 40001 bei veraltetem Snapshot, 55P03 bei gehaltenem Lock, fachliche Ablehnung nach frischer Transaktion, zulässige Restbuchung, eindeutige Benutzerzuordnung und unveränderte fremde Projektreservierung. Pflichtmarker im CI-Log. Skript lokal syntaxgeprüft, Schutz gegen falsche Datenbank/fehlende CI-Kennung geprüft; tatsächliche Ausführung mit echtem Odoo steht auf neuer SHA noch aus. Zwei getrennte ORM-Sitzungen, kein Nachweis zweier separater HTTP-Worker. Kein zusätzlicher Entwicklungsauftrag oder separate Automation.

## Grenzen

GitHub-API verfügbar; direkter Git- und Odoo.sh-DNS fehlgeschlagen. Chromium 144 tatsächlich gestartet, Navigation zum vorgegebenen Branch ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder gelesenen Enterprise-Logs; keine lokale Odoo-/PostgreSQL-Laufzeit. Bestehender PR unangetastet. Keine Datenkorrektur, keine Produktivdaten, kein Merge/Force-Push.

Offen bleiben insbesondere native Mehrfachallokation bei tatsächlicher Bestellerzeugung (7→3 / 2→1) samt allen Mengen-/Kostenlesern und revisionsübergreifende Nachtragsabrechnung. Dieses Paket ist eine operative Journalintegritätskorrektur mit echter Konkurrenz-Testanbindung, keine Aggregationsumsetzung und keine Gesamtabnahme.
