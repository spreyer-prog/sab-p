# Native Bestelllebenszyklus-Regression – Korrektur des roten Community-Laufs

20.12.2026; Ausgang `2cb9215508e0a4d8509ce1fa5cc7655b3e992a12`, Modul 19.0.5.178.223 (unverändert).
Ausschließlich Entwicklungsbranch `agent/leitfaden-gesamtstand`.

## Tatsächlich gelesene Nachweise

- [Schnelltests 50610269341](https://github.com/spreyer-prog/sab-p/actions/runs/50610269341): completed/success, 1880 isolierte Python-Prüfungen OK; JavaScript-Job success.
- [Community 50610269376](https://github.com/spreyer-prog/sab-p/actions/runs/50610269376): completed/failure. Job 156164824572 meldet 2 failed, 0 error(s) of 434 tests. Beide fehlgeschlagenen Subtests gehören zu test_native_order_approval_and_confirmation_caught_failure_are_atomic: button_confirm löst die erwartete ValidationError nicht aus; button_approve trifft nach dem ersten Subtest auf to approve statt draft.
- Die Quellcodeprüfung von sab_odoo_purchase_approval.py zeigt den Grund: der SAB-P-Zweig der alten nativen button_confirm-Aktion schreibt to approve und postet einen Auditvermerk, ohne die vom ursprünglichen Test gepatchte Bedarfssynchronisierung aufzurufen. Dadurch war der Fehlerpunkt nicht erreichbar und der folgende Subtest hatte eine falsche Ausgangsannahme. Die beiden Fehler beweisen keinen Defekt des neuen Savepoints, aber auch keine erfolgreiche native Abnahme.

## Konkrete Korrektur

Keine Änderung am Geschäftsmodell und keine Wiedereinführung einer zusätzlichen
Benutzer-Freigabestufe. Der native Regressionstest injiziert den Fehler jetzt
nach der tatsächlich ausgeführten expliziten Auditnachricht für den jeweiligen
Pfad. Er prüft drei unterschiedliche Übergänge: draft -> to approve, direkte
Freigabe draft -> purchase und Freigabe alter Vorschläge to approve -> purchase.
Vor dem Fehler müssen Zielstatus und bei Freigabe tatsächlich erzeugte Pickings
und Moves vorhanden sein. Nach Abfangen ohne Caller-Savepoint werden ursprünglicher
Status, keine Pickings/Moves, unveränderte Bedarfsidentität, Allokation und
Auditnachrichten geprüft. Anschließend echte erfolgreiche Wiederholung mit
genau einem Picking. Storno- und Löschregressionen bleiben unverändert.

Lokale Python-Syntax des identisch formulierten neuen Methodenkörpers geprüft.
Keine lokale native Odoo-/PostgreSQL-Laufzeit. Der vollständige native
Testnachweis des neuen Commits bleibt bis zur Ausführung der Community-CI offen.
Die Modulversion bleibt unverändert, weil nur der Test und Dokumentation geändert werden.

## Umgebung und Grenzen

GitHub-API und Live-Branchabfrage verfügbar; direkter Git-Checkout und Odoo.sh-DNS
fehlgeschlagen. Chromium 144.0.7559.96 tatsächlich gestartet; Navigation zum
vorgegebenen Odoo.sh-Entwicklungsbranch meldet ERR_BLOCKED_BY_ADMINISTRATOR.
Kein authentifizierter Browser, keine Build-ID/Installations-/Serverprotokolle.
Kein lokaler vollständiger Checkout. Keine aktiven GitHub-Actions-Läufe auf
dem Entwicklungsbranch bei der Vorprüfung. Nicht einsehbare fremde lokale
Arbeitsstände bleiben ein Restrisiko; erwarteter HEAD wird vor Ref-Update erneut geprüft.
Keine Änderungen an main, kein Merge/Force-Push, keine Produktiv- oder
historischen Buchungsänderungen.

Die beiden bekannten Aggregationslücken 7 statt 3 und 2 statt 1 sind aus
der vorigen Dokumentation offen; der rote aktuelle Community-Lauf liefert
keinen neuen Aggregationsabnahmenachweis. Die operative Mehrfachallokation
und revisionsübergreifende Nachtragsabrechnung bleiben unerledigt.
