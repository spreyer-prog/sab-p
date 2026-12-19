# Direkter technischer Artikelaustausch / Entfall über mehrere Verteiler – 19.0.5.178.188

18.12.2026, Ausgang `a6c40200b77f762bc67b70e1410508ff72ff289e`, ausschließlich `agent/leitfaden-gesamtstand`.

## Ausgangsnachweise
- [Schnelltests 50354114969](https://github.com/spreyer-prog/sab-p/actions/runs/50354114969) und [Community 50354115299](https://github.com/spreyer-prog/sab-p/actions/runs/50354115299) completed/success. Gelesene tatsächliche Logs: 1648 Python-Testfälle, 19 JS-Tests, 0 Fehler/Failures bei 417 nativen Tests, 8 PostgreSQL-Tests, 4 reale ORM-Konkurrenzszenarien, 2 Mindestbestandsproben. Reale Community-GUI einschließlich direktem Entfernen UV2 PASS: UV1 84, UV2 0, UV3 80; Angebotsbasis 180, aktuell 164, freigegebener Technikstand UV3 90.
- Separate native Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine vollständige Abnahme.
- GitHub-API verfügbar; direktes DNS für github.com/api.github.com/www.odoo.sh fehlgeschlagen; Chromium tatsächlich gestartet, Branch-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs; keine lokalen Odoo-/PostgreSQL-Binaries. Keine Statuschecks am Ausgangscommit.

## Operative Änderung
Direkte Sammelaktionen Tauschen/Entfernen für mindestens zwei aktuelle bearbeitbare technische Verteiler desselben Artikels. Die explizite Beschriftung nennt die Zahl der betroffenen Entwurfsverteiler. Die bereits vorhandene Mehrfachauswahlliste bleibt für gezielte Teilmengen erhalten. Die bestehenden Dialoge zeigen exakt die ausgewählten Zuordnungen, Kosten und Änderungsgrund; keine sofortige Mutation beim Linkklick. Freigegebene, fremde, entfernte, optionale anders klassifizierte oder unpassende Artikel/Einheiten werden nicht einbezogen.

Einzel- und Sammeldialoge erhalten einen unveränderlichen serverseitigen Umfang. Beim Bestätigen wird derselbe Umfang unter bestehenden Auftrag-/Schranksperren erneut ermittelt. Neu hinzugekommene oder entfallene passende Zuordnungen sperren den veralteten Dialog; bestehender Einzelzeilen-Fingerprint bleibt zusätzliche Prüfung. Keine Änderung der Freigabe, Preise der Angebotsbasis oder Historie. Kein sudo für technische Materialmutation. Kein produktiver Datensatz.

## Prüfungen und Grenzen
Lokal: 7 isolierte Python-Prüfungen der neuen Scope-/Dispatch-/Bestätigungsmethoden mit Testdoppeln und Syntaxprüfung dieser Fragmente; 6 isolierte JS-Parserfälle erfolgreich. Kein vollständiger lokaler Checkout oder Odoo-Laufzeit. Repository-Regressionen für Renderer, JS-Dispatch, zwei native E2E-Fälle (UV1/UV2 tauschen, anschließend entfernen, UV3 freigegeben unverändert, veralteter Umfang, Rollen und Scope-Schutz) sowie verpflichtende echte Community-GUI-Prüfung beider Dialoge mit Verwerfen ergänzt. Native Ausführung und Enterprise/GUI des neuen Commits noch separat nachweisen; neuer Umfang ist noch nicht mit konkurrierenden realen Odoo-Sitzungen nachgewiesen.

Keine native Bestellaggregation und keine revisionsübergreifende Nachtragsabrechnung in diesem Paket. PR #1 unangetastet, kein Merge/Force-Push und keine zusätzliche Automation. Nächster zentraler Funktionsschritt bleibt der gekoppelte Umbau der nativen Bestellzeilen, Materialallokationen und Lager-/Kostenpfade.
