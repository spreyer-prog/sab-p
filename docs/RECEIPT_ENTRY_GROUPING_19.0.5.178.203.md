# Sammelerfassung kompatibler Artikel im direkten Wareneingang – 19.0.5.178.203

Ausgang `af5e542b70a357193a44616f0288be901d52671f`. Ausschließlich agent/leitfaden-gesamtstand.

## Operative Änderung
Der tatsächliche Dialog „Wareneingang buchen“ fasst kompatible vorhandene native Bestellzeilen zusammen. Der Schlüssel enthält explizite Lieferantenartikelidentität, Projekt-/Lagerverwendung, Produkt, Einheiten, Bestelltext, Netto-Preis/ Rabatt, exakten Liefertermin und Steuern. Unklare Altzuordnungen, Sonderwege/Analytik, verschiedene Konditionen und bereits überlieferte Zeilen bleiben getrennt. Nur offene Gruppen werden angezeigt; abgeschlossene passende Mitglieder fließen in kumulierte Bestellt/Erhalten-Werte ein, nicht in Buchungsmengen. Projekt- und freie Lagerverwendung bleiben absichtlich getrennt.

Die interne Zuordnung der Teilmenge folgt stabil der angezeigten Reihenfolge der nativen Bestellzeilen. Für andere Zuordnung und mehrdeutige Überlieferung gibt es eine Einzelpositionsansicht. Umschalten lädt den aktuellen Stand neu und verwirft nach Bestätigung nur die Dialogeingabe. Bei der Buchung werden Gruppen, Mengen und Mitgliedschaft unter den bestehenden Transaktionssperren neu ermittelt; alle nativen Bewegungs-, Restmengen-, Rechte-, Rechnungs- und Nachbuchungsprüfungen bleiben wirksam. Kein Umbau historischer Bestellungen, keine neue native Buchungslogik.

Dies ist die operative Erfassungsgruppierung (Punkte 4/11), **nicht** die geforderte kommerzielle native Bestellaggregation (Punkte 2/7). Die native Bestellzeilenanzahl bleibt unverändert. Mehrfachallokation einer einzigen nativen Bestellzeile, projektübergreifende Nachtragsabrechnung und Enterprise-Abnahme bleiben offen.

## Nachweise
Ausgangs-SHA: Schnelltests [50478457808](https://github.com/spreyer-prog/sab-p/actions/runs/50478457808) und Community [50478457817](https://github.com/spreyer-prog/sab-p/actions/runs/50478457817) success; tatsächliche Logs 1730 Python-Prüfungen, 21 JavaScript, 421 native Odoo-Tests, 8 PostgreSQL-Tests, vier unabhängige ORM-Szenarien, beide Mindestbestandsproben und Live-Matrix-GUI PASS. Native Bestellaggregation weiterhin 7 statt 3 und 2 statt 1.

Neue lokale Helferprüfungen: 8/8 erfolgreich (Teil/Rest, Altmenge, Konditionen, getrennte Nutzung, Übermenge, Duplikate), Syntax der Helfer-/Testdatei erfolgreich; ursprünglicher Mengengitterhelfer lokal nachgebildet. Neue native Regression mit zwei echten synthetischen Projekten, einem gemeinsamen Artikel, Gruppen-/Einzelansicht, Überlieferungssperre, Teil-/Restbuchung, veraltetem Dialog und unveränderten Allokationen ergänzt; noch nicht ausgeführt. Vollständige Kandidaten-CI und GUI-Abnahme offen.

Direkte Git-/Odoo.sh-DNS-Auflösung fehlgeschlagen; Chromium 144 gestartet, Navigation nach 14 s ohne DOM beendet. Kein authentifizierter Odoo.sh-Zugang, Build-ID oder install.log/odoo.log verfügbar. Kein lokales Odoo/PostgreSQL. Kein Produktivzugriff, kein Merge/Force-Push.

Nächster Schwerpunkt bleibt die native kommerzielle Mehrfachallokation; diese Erfassungsfunktion ersetzt sie nicht.
