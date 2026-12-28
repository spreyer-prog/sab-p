# Verteilerauswertung: nicht zugeordnete Positionen und LV-Einstieg – 28.12.2026

Ausgang `43940cc8f50b1877f2bd832f959d6a43723d14de`, Modul 19.0.5.178.433; Kandidat 19.0.5.178.434. Ausschließlich agent/leitfaden-gesamtstand.

## Funktion
- Bestehenden Button „Verteiler auswerten“ auch in regulärer LV-Kalkulation verfügbar machen (Projektleitung, bestehende serverseitige Rollenprüfung unverändert).
- Separate Liste der Angebotspositionen ohne eindeutige Verteilerzuordnung mit LV-Position, Text, kalkuliertem Material-/Hilfsmaterial-EK und Planzeit. Kein Einsortieren auf Verdacht, keine Änderung der Kalkulation oder freigegebenen Referenzen.
- Nicht eindeutig einem Verteiler zugeordnete aktive, nicht-optionale Einkaufsbedarfe im ausgewerteten beauftragten Auftragsumfang separat als Klärfälle zeigen; Bestell-EK nicht erfinden. Zuordnung zum richtigen Auftrag, Projekt und Verteiler prüfen, nicht lesbare Quellen ohne Offenlegung fremder Inhalte kennzeichnen.
- Die Summenzeile enthält nur tatsächlich zugeordnete Verteiler; unzugeordnete Werte bleiben ausdrücklich außerhalb. Flache LV-Struktur wird nicht künstlich in Verteiler aufgeteilt. Die übrigen bestehenden Kosten-/Zeitspalten, native Lager-/Bestell-/Rechnungsprozesse und Rollen unverändert.

## Prüfung und Grenzen
Ausgang: Schnelltests [52233165227](https://github.com/spreyer-prog/sab-p/actions/runs/52233165227) und [Community 52233165248](https://github.com/spreyer-prog/sab-p/actions/runs/52233165248) completed/success. Gelesener Community-Job 161525385064: 627 reguläre native Tests, 0 failures/errors; alle drei Aggregationsproben, beide Mindestbestandsproben und Community-Matrix-GUI PASS; die vier Materialpreiswarnungsregressionen wurden gestartet.

Kandidat: fünf lokale isolierte Tests des exakten neuen Methodenfragments (FNV-1a 03d16444): zugeordnete Positionen ausgeschlossen; fehlender/fremder Einkaufsbezug unbekannt; Entwurf ohne Einkaufszugriff; unlesbare Quelle ohne Referenzleck; flaches LV; nichtfinite EK unbekannt (fünf Testmethoden). Python-Fragmente (native Regression e1f3093d, HTML-Einbindung 94e75caf) und XML-Attribut syntaktisch geprüft. Neue native LV-/View-Regression im bestehenden TestCabinetFirstBom ergänzt. Keine lokale Odoo-Runtime, daher neue native Integration und aktuelle Enterprise-GUI ausdrücklich noch nicht bestätigt.

GitHub-API verfügbar; direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen, isolierter Chromium ohne Projekt-DOM. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Logs. Hauptdokumente und Abnahmechecklisten abgerufen und relevante Abschnitte ausgewertet, nicht sämtliche historischen Detailverweise einzeln gelesen; externe Arbeitsstände nicht vollständig einsehbar, offener Rebase-PR unberührt. Keine Subagenten verfügbar. Kein main, Merge, Force-Push, keine Produktiv- oder historische Datenänderung.

Nächster Schritt: tatsächliche Kandidaten-CI, danach synthetische Live-Abnahme der Fertigung → Einlagerung → Auslieferung, reale Material-/Herstellkostenquellen und sichtbare Verteilerauswertung. Keine vollständige Abnahme behauptet.
