# 17.12.2026 – NTG: gemischte Mengen-/Nettobetragsabrechnung (19.0.5.178.166)

Ausgang `25925a5d76cc70a8b6e9e86fb9aa937f1c9861a7`, ausschließlich `agent/leitfaden-gesamtstand`. GitHub [Schnelltests 50106433792](https://github.com/spreyer-prog/sab-p/actions/runs/50106433792) und [Community 50106433885](https://github.com/spreyer-prog/sab-p/actions/runs/50106433885) laut tatsächlich gelesener Run-/Job-Metadaten completed/success. Keine einzelnen Testzahlen aus nicht gelesenen Logs ableiten. GitHub-Commitstatus enthält keine Odoo.sh-Statusmeldung. Offener PR #1 unangetastet.

## Operativer Fehler und Korrektur

Bei offenen Einkaufsnachträgen konnte eine Schlussrechnung die bisherige Prüfung umgehen, wenn eine Vertragszeile durch vollständige Menge und eine andere durch vollständigen positiven Nettobetrag erschöpft war. Beispiel: A beauftragt 10 x 100 EUR, fakturiert 10 x 90 EUR; B beauftragt 2 x 100 EUR, fakturiert 1 x 200 EUR. Weder sämtliche Mengen noch sämtliche Nettobeträge waren global ausgeschöpft. Auf Zeilenebene war aber keine Position mehr normal abrechenbar. Jetzt wird zusätzlich jede Position anhand ihrer eigenen Mengen- oder positiven Nettobetragsgrenze geprüft. Die bisherigen beiden globalen Sperren bleiben unverändert; negative Vertragspositionen bleiben in der zusätzlichen Prüfung mengenbezogen, keine Verrechnung unterschiedlicher Zeilen. Echte offene Teilrechnungen, gebuchte Gutschriften und die vorhandene Transaktionssperre bleiben berücksichtigt. Kein automatischer Wechsel der Vertragsbasis, keine Veränderung historischer Rechnungen, keine Produktivdaten.

## Tests und Grenzen

Lokal zehn isolierte synthetische Python-Fälle an rekonstruierten Ausgangs-/Kandidatenmethoden: Ausgang drei Fehler (gemischte aktuelle Rechnung, gemischte Historie, negative Zeile mengenmäßig ausgeschöpft); Kandidat zehn bestanden. Syntaxprüfung des lokalen Kandidaten erfolgreich. Neun Subfälle in vorhandener isolierter Testdatei ergänzt; bestehende native Regression um beide gemischten Richtungen und unveränderte echte Teilrechnung erweitert. Keine lokale Odoo-Laufzeit; die vollständigen Dateien und neuen nativen Fälle werden erst durch die CI des neuen Commits geprüft. Kein vorweggenommener Integrationserfolg.

GitHub-API verfügbar; direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144.0.7559.96 tatsächlich gestartet; Navigation mit ERR_BLOCKED_BY_ADMINISTRATOR gesperrt. Kein authentifizierter Odoo.sh-Browser, keine aktuelle Build-ID, kein install.log/odoo.log. Isolierter SHA-basierter Git-API-Kandidat, kein vollständiger lokaler Checkout. Kein Merge, kein Force-Push, keine Produktivdaten.

## Offen

Die native projekt-/schrankübergreifende Bestellaggregation (zuletzt dokumentiert 7→3 bzw. 2→1) ist weiterhin nicht operativ umgesetzt. Die vollständige revisionsübergreifende Abrechnungsbasis einschließlich genehmigter Nachträge bleibt offen; dieses Paket schützt lediglich den nativen Buchungseinstieg bei offenen Nachträgen. Nächster Schritt: gemeinsame persistente Mehrfachallokation mit Bestellerzeugung, Lagerbewegungen, Retouren und Rechnungszuordnung; keine isolierte Zeilenfusion. Vollständige Enterprise-/GUI-Abnahme nicht nachgewiesen.
