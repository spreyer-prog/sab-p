# 20.12.2026 – Community-GUI-Abnahme der technischen Sammelergänzung

Basis `4692d017c1c9332b012019fa658922bdc6b64490`, Modul 19.0.5.178.230 (unverändert), ausschließlich agent/leitfaden-gesamtstand.

## Tatsächlicher Ausgangsnachweis
- [Schnelltests 50658678603](https://github.com/spreyer-prog/sab-p/actions/runs/50658678603) success; gelesener Python-Job 156316345093 meldet 1928 Tests.
- [Community 50658678616](https://github.com/spreyer-prog/sab-p/actions/runs/50658678616) success; Job 156316345644: 0 failed, 0 error(s) of 436 tests; 8 PostgreSQL-Tests, 4 reale ORM-Parallelszenarien, beide Mindestbestandsproben PASS. Reale Matrix-GUI für Technik, Einkauf, Lieferantenauswahl, Mengenänderung, Austausch und Entfernung PASS.
- Beide separate native Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 bzw. KNOWN_FAIL_2_INSTEAD_OF_1. Keine fachliche Aggregationsabnahme.

## Ergänzter echter GUI-Test
Bestehender isolierter Community-Browserlauf (sab_ci; keine neue Automation) führt nach UV1-Austausch, UV2-Entfernung und UV3-Freigabe/-Einkauf die operative Schaltfläche für Sammelergänzung als Nichtadmin-Techniker aus. Öffnen/Abbrechen ohne Materialänderung; Auswahl der zwei Entwurfsverteiler, neuer synthetischer Artikel, 2 Stück je 13 EUR, Vorschau 26/52 EUR, Bestätigung und Übernahme. Tatsächliche neue Matrixzellen müssen sofort sichtbar sein; anschließend werden die persistierten Einzelstücklisten, unveränderte Altzeilen, Angebots-/Freigabestände, Revisionen und Kosten je Verteiler geprüft: UV1 110, UV2 26, UV3 80; gesamt 216 EUR, Angebotsbasis 180 EUR, UV3 Technik-EK 90 EUR. Screenshots im vorhandenen CI-Artefakt. Kein produktiver Modellcode geändert; keine native Aggregation.

Lokale Syntaxprüfung des neuen Helfers erfolgreich. 8/8 isolierte Assertionszenarien des tatsächlichen Helfers (gültiger Zustand sowie manipulierte Freigabe, Basis, Menge, Revision, Umfang, Altzeile und Preis) bestanden. Der lokal geprüfte Helfer hat Git-Blob `71feac9a5367a18407d96f39744ff3ad01db00a7`. Kein lokal ausgeführter Odoo-GUI-Test; der neue Test muss in der bestehenden CI erfolgreich laufen. Neue CI- und Enterprise-Abnahme offen.

## Umgebung und Grenzen
GitHub-API und Ausgangs-HEAD verifiziert, offener PR #1 auf demselben Branch, nicht gemergt. Direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Standard-Playwright-Browser fehlt; System-Chromium 144.0.7559.96 tatsächlich gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder Logs; keine Combined-Status-Einträge am Ausgangscommit. Kein lokales Odoo/PostgreSQL. Isolierter SHA-basierter Arbeitsstand, keine historische oder produktive Datenänderung. Keine neue Automation.
Nächster großer Funktionsschritt bleibt die operative Mehrfachallokation im nativen Bestell-/Bedarfs-/Lager-/Rechnungsverbund; die neue GUI-Prüfung löst diesen offenen Punkt nicht.
