# Gemeinsame Mindestbestandsauffüllung nach echter Kommissionierung (.212)

19.12.2026. Nur Entwicklungsbranch agent/leitfaden-gesamtstand.
Ausgang: 88d0bf3284e7ff1beaeded558c7c7c3cb68c8168 / 19.0.5.178.211.
Kandidat: 19.0.5.178.212.

## Operative Korrektur

Bisher sperrte die gemeinsame native Bestellerzeugung jeden Bedarf mit einer bereits kommissionierten Menge; auch das Journal wies die vollständig passende Freigabe-/Entnahmekombination ab. Dadurch konnte ein abgeschlossenes Projekt die automatische Mindestbestandsplanung eines nachfolgenden Projekts blockieren.

Die operative Planung berücksichtigt nun tatsächlich abgeschlossene, direkte SAB-P-Kommissionierungen vom nachgewiesenen Lagerstammplatz an den vorhandenen Produktionsort. Native Bewegung, Vorgang, Firma, Lager, Artikel, Referenzeinheit, Projekt, Beschaffungspaket und Schrankzuordnung müssen zusammenpassen. Unbekannte oder nicht direkt zuordenbare Produktionsentnahmen, verknüpfte Folge-/Rückbewegungen und unvollständige Sichtbarkeit werden nicht geschätzt. Jede native Entnahme erfordert genau eine chronologisch passende Reservierungsfreigabe und eine Entnahme im bestehenden SAB-P-Journal; Summen müssen den kommissionierten Mengen je Bedarf, aktuellen Reservierungen und physischen Lagerquants entsprechen. Es wird keine Lagerbewegung erzeugt, kein historischer Datensatz verändert und keine Buchung umgedeutet. Der bestehende Firma-/Produkt-Transaktionsschutz bleibt erhalten.

Beispiel: A bestellt 11 (6 Projektbedarf + 5 Mindestbestand). Nach vollständigem Zugang und Kommissionierung von 6 bleiben 5 frei. B benötigt 4; der neue Vorschlag soll 4 statt 9 betragen. Ebenso beim Zugang/der Kommissionierung von erst 3 Stück, wenn die offenen 8 Stück von A durch tatsächliche native Bewegungen nachgewiesen sind. Mehrlager-/Mehrschrittwege, nicht belegte Entnahmen, Rückbuchungen von Kommissionierungen und weitere nicht abgeglichene Bestände bleiben gesperrt.

## Nachweise / Abnahmegrenzen

Ausgang .211: GitHub Schnelltests [50532955441](https://github.com/spreyer-prog/sab-p/actions/runs/50532955441) und Community [50532955392](https://github.com/spreyer-prog/sab-p/actions/runs/50532955392) success. Gelesene Logs: 1803 Python-Testfälle, 21 JavaScript-Testfälle, 428 native Odoo-Tests mit 0 Fehlern, 8 PostgreSQL-Tests, 4 reale ORM-Parallelfälle, 2 Mindestbestandsproben PASS, Community-Matrix-GUI einschließlich Einkauf, Lieferantenzuordnung und Materialänderungen PASS. Beide projektbezogenen Aggregationsproben bleiben KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.

Kandidat .212: alter Journalpfad mit exakt abgeglichener Kommissionierung lokal reproduziert (ValueError). Elf isolierte Prüfungen der neuen Journal-/Nachweismethoden mit synthetischen Testdaten erfolgreich, Python-Syntaxprüfung der lokal geprüften Dateien und Methode erfolgreich. Der neue operative native Bestellpfad und zwei zusätzliche echte Odoo-Regressionen für Teil- und Vollkommissionierung sind eingebunden; vollständige Kandidaten-CI, native Laufzeit und Enterprise-GUI stehen noch aus. Die alten getrennten Mindestbestandsdiagnosen werden nicht durch neu geerbte Standardtests erweitert.

Chromium 144 tatsächlich gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; Git-/Odoo.sh-DNS im Container nicht verfügbar. GitHub-API verfügbar. Kein lokales Odoo/PostgreSQL. Keine Odoo.sh-Build-ID/Enterprise-Logs. Keine Produktivdaten, keine historischen Korrekturen, kein Merge/Force-Push.

Die native projektbezogene Mehrfachallokation und revisionsübergreifende Nachtragsabrechnung sind weiterhin nicht gelöst; dies ist keine Gesamtfreigabe.
