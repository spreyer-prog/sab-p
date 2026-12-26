# 16.12.2026 – Beschaffungs-Dashboard: Projektname / CSS-Spezifität (19.0.5.178.147)

Ausgang 504a7d49ac215c9d3da45c670f91213b55434b44; ausschließlich agent/leitfaden-gesamtstand.

## Tatsächlicher Fehler und Korrektur

[Schnelltests 49852183860](https://github.com/spreyer-prog/sab-p/actions/runs/49852183860), Job 153614177960: 1430 Tests, zwei fehlgeschlagene Subtests, keine übersprungenen Tests. Chromium-Installation, Browserstart, Syntax und JavaScript erfolgreich. Bei 1600 und 900 px erhielt der Projektname 105 statt 240 px Mindestbreite. CSS :is() übernimmt die höchste Spezifität seiner Alternativen, auch wenn nur der weniger spezifische Dashboard-Selektor zutrifft. Die allgemeine Spaltenregel überstimmt daher die bisherige Dashboard-Namensregel. Die gezielte Namensregel erhält eine zusätzliche Bedingung auf den vorhandenen Projektname-Header; die tatsächlich zutreffende Namensregel setzt 240/340 px. Keine Änderung der Daten, Rollen, Ansichten, Buchungen oder Matrixlogik. Bestehende Browserregression bleibt aktiv und prüft zusätzlich Kopfzelle, Maximalbreite, normale MA-Spaltenbreite und optional eingeblendeten Projektlink.

Lokale Chromium-Prüfung mit den exakt rekonstruierten relevanten Selektoren und synthetischer Tabelle: acht Kombinationen (900/1600 px, Projektlink sichtbar/verborgen, name/data-name), alle acht mit Ausgangs-CSS fehlgeschlagen, alle acht mit Kandidaten erfolgreich; außerdem normale MA-Spalte und Rückfall ohne Dashboard-Identität geprüft. Keine vollständige lokale Suite oder laufende Odoo-GUI. Neue CI separat nachweisen.

## Laufzeitnachweis des Ausgangscommits

[Community 49852184061](https://github.com/spreyer-prog/sab-p/actions/runs/49852184061), Job 153614183880, 388 echte Odoo-Tests ohne Fehler, 5 PostgreSQL-Prüfungen und 2 Mindestbestandsproben PASS. Separate Aggregationsproben weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine fachliche Aggregationsabnahme.

Direkter Git-/Odoo.sh-DNS fehlgeschlagen; Chromium 144.0.7559.96 gestartet und gesteuert, Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log verfügbar. GitHub-API verfügbar, Statusliste des Ausgangs-SHA leer. Kein vollständiger lokaler Checkout oder Odoo-Laufzeit. PR #1 unangetastet. Keine Änderung an main, kein Merge/Force-Push, keine historischen oder produktiven Daten.

Die eigentliche projektübergreifende Mehrfachallokation und revisionsübergreifende Abrechnung bleiben offen. Diese Fehlerkorrektur ersetzt sie nicht. Kandidaten-CI und Odoo.sh/GUI noch offen.
