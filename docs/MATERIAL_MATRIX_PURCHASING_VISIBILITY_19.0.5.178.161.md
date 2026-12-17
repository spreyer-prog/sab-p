# Sichtbare operative Einkaufs-Materialmatrix – 19.0.5.178.161

## Ausgang und Nachweis (17.12.2026)
Nur Entwicklungsbranch `agent/leitfaden-gesamtstand`; Ausgang `7c27239e4521230df06dae19535c77db865e8fac`.
Schnelltests [50025787435](https://github.com/spreyer-prog/sab-p/actions/runs/50025787435) success, tatsächlich gelesener Python-Job 154210504822: 1501 Testfälle; JavaScript-Job 154210504297 success.
Community [50025787353](https://github.com/spreyer-prog/sab-p/actions/runs/50025787353) failure. Tatsächlich gelesener Job 154210505018 und [Artefakt 17101937999](https://github.com/spreyer-prog/sab-p/actions/runs/50025787353/artifacts/17101937999), commit.txt identisch: 397 reguläre native Tests, null Failures/Errors, 5 PostgreSQL-Paralleltests, 2 Mindestbestandsproben PASS. Getrennte Aggregationsdiagnosen 7 statt 3 und 2 statt 1 weiterhin negativ. Live-Mengenänderung, Technikfreigabe und UV3-Übergabe bestanden. Der Käufer öffnet nun die Paketmaske ohne den bisherigen Produktions-ACL-Fehler, aber der erwartete Lieferantenlink ist nicht im DOM. Screenshot matrix-gui-buyer-failure.png zeigt die geöffnete Paketmaske; Serverlog matrix-gui-server.log zeigt erfolgreiches web_read und keine erneute Produktions-ACL-Abweisung in diesem Pfad. Separat im Serverlog fehlende Filestore-Dateien der isolierten Testdatenbank; keine Zuordnung dieses Befunds zur fehlenden Matrix behauptet.

## Fehlerursache und Korrektur
Die ursprüngliche View sab_bom_cabinet_first_form enthält das tatsächlich berechnete HTML mit dem bestehenden sab_material_matrix-Widget. Die spätere View sab_bom_material_control_form (Priorität 10000) überschreibt die Unsichtbarkeit seines Eltern-Elements mit `bom_scope != 'procurement' or sab_cabinet_first`. Damit wird das Widget gerade im neuen Einkaufsablauf absichtlich ausgeblendet, obwohl die native Regression sein Feld und web_read nachweist. Die Einschränkung auf Nicht-Beschaffungspakete bleibt bestehen; das vorhandene Widget wird einmalig vor die Stammdaten in einen einspaltigen Abschnitt verschoben. Keine neue Liste, keine neuen Berechtigungen, keine Änderung der Lieferantenauswahl, Kosten-, Reservierungs- oder Buchungslogik, kein historischer Datenzugriff.

## Prüfungen
Vier lokale isolierte Python/XML-Prüfungen an nachgebauten, aus den gelesenen View-Ausschnitten übernommenen Selektoren und Kandidatenfragmenten erfolgreich: Ausgang blendet den neuen Beschaffungsablauf aus, Kandidat zeigt beide Beschaffungstypen, andere Stücklisten bleiben ohne Matrix; Widget einmalig verschoben, Exportbedingungen unverändert. Kein lokaler vollständiger Odoo-View-Compiler. Neue Schnelltest-Quellcodeprüfungen und bestehende native Käufer-Rollenregression um kompilierten Eltern-Modifikator, Layout und Widget-Eindeutigkeit erweitert. Echte Browserprüfung bleibt unverändert fachlich verpflichtend, zusätzlich Sichtbarkeit des Widgets selbst. Kandidaten-CI, Einkaufs-GUI und Enterprise-Abnahme offen.
Chromium 144 tatsächlich gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; Git-HTTPS DNS-Auflösung fehlgeschlagen, kein lokales Odoo/PostgreSQL/Docker. GitHub-API verfügbar; Kandidat aus festem SHA mit atomarem Git-Baum und HEAD-Prüfung, keine Änderungen an main oder Produktivdaten.

## Offen
Erneuter Käufer-Browsertest: Lieferantenauswahl, UV3 9→10 und unveränderliche Angebots-/Technik-EK 60/90 bei aktuellem EK 100. Danach operative mengenbezogene Mehrfachallokation für Bestellaggregation und revisionsübergreifende Nachtragsabrechnung. Kein vollständiger Abnahmenachweis.


## Nachprüfung des veröffentlichten Stands

Siehe [Live-Lieferantenauswahl 17.12.2026](LIVE_MATRIX_SUPPLIER_PICKER_2026-12-17.md): 397 reguläre native Tests erfolgreich, Matrix- und Lieferantenzugang erreicht, separate verschachtelte Auswahldialog-Abnahme korrigiert, erneuter CI-Nachweis noch offen.
