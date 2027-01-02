# Direkte technische Mengenänderung aus der Verteilermatrix – 19.0.5.178.189

18.12.2026; Ausgang `7aef992c95c427e46746686123a11550d41d129d`; nur `agent/leitfaden-gesamtstand`.

## Ausgangsnachweise
- [Schnelltests 50364817771](https://github.com/spreyer-prog/sab-p/actions/runs/50364817771) und [Community 50364817808](https://github.com/spreyer-prog/sab-p/actions/runs/50364817808) abgeschlossen/success. Gelesene Logs: 1648 Python-Testfälle, 20 JavaScript-Tests, 419 native Tests ohne Failures/Errors, 8 PostgreSQL-Tests, 4 reale ORM-Konkurrenzszenarien, beide Mindestbestandsproben PASS. Reale Community-GUI: direkte Mehrfachaustausch-/Entferndialoge UV1/UV2 ausgewählt, UV3 ausgeschlossen, Verwerfen unverändert PASS; direkte Einzeländerungen und Einkaufszuordnung PASS.
- Aggregationsdiagnosen separat weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.
- GitHub-API verfügbar; direkter DNS für github.com/api.github.com/www.odoo.sh fehlgeschlagen. Chromium 144 tatsächlich gestartet, Branch-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs; keine lokalen Odoo-/PostgreSQL-Binaries.

## Operative Änderung
Direkte Aktion „Menge je Zuordnung“ neben den bestehenden technischen Verteilermengen und für mindestens zwei aktuelle bearbeitbare Verteiler. Nutzt den vorhandenen auditierten Mengendialog samt Auswahl, Vorschau, Grund und expliziter Bestätigung. Neue Menge gilt je ausgewählter Materialzuordnung, ausdrücklich nicht als verteilte Gesamtmenge; bestehender Einzelpositionseditor für unterschiedliche Mengen bleibt erhalten. Der gleiche serverseitige Scope-Fingerprint und die bestehenden Auftrag-/Schranksperren wie bei direktem Austausch/Entfernen schützen auch diesen Einstieg. Freigegebene Verteiler, eingefrorene Angebots-/Technikwerte, Artikel und EK unverändert; keine pauschale zweite technische Freigabe. Keine Änderung der Bestell-/Lagerbuchungshistorie.

## Tests und Grenzen
Lokal: 6 isolierte Python-Prüfungen an Kandidaten-Methodenkörpern mit Testdoppeln/HTML-Fragmenten und Syntaxprüfung, 8 isolierte JS-Parserfälle bestanden. Kein lokaler vollständiger Checkout oder Odoo-Laufzeit. Repository-Regressionen für Renderer/JS/Rollen/Scope, positive native Einzel- und Sammeländerung, veraltete Auswahl, Kosten und unveränderliche Basis ergänzt. Verpflichtende reale Community-GUI führt UV1 von 6 auf 7 und danach UV1/UV2 je auf 6 zurück (UV3-Einkaufsstand 10 und Technik-EK 90 unverändert), prüft tatsächliche ORM-Daten und Matrix-Kosten. Neue vollständige CI und Enterprise sind nicht vorab nachgewiesen.

Keine native Bestellaggregation und keine revisionsübergreifende Nachtragsabrechnung in diesem Paket. Die bestehende operative Einzelzuordnung bleibt bis zum gemeinsam getesteten Umbau sämtlicher Lager- und Rechnungswege verbindlich. PR #1 unangetastet; kein Merge/Force-Push, keine Produktivdaten, keine zusätzliche Automation. Vollständige Abnahme offen.
