# Lieferanten unmittelbar im Einkauf zuordnen

## Verbindliche Nutzeranforderung vom 09.12.2026

Der Screenshot `grafik(6).webp` zeigt die Gesamtmaterialliste und einen
Bestellvorschlag, der wegen fehlender Lieferantenartikel abbricht. Der Nutzer
verlangt einen unmittelbar bedienbaren Anschluss:

1. Bei fehlenden Lieferanten fragen: **Lieferanten jetzt zuordnen?**
2. Nach der Bestätigung direkt das Auswahlfenster öffnen. Die betroffenen
   Artikel sind bereits festgelegt und müssen nicht erneut gesucht werden.
3. Lieferanten auswählen beziehungsweise einen Lieferantenartikel anlegen,
   anschließend zum bestehenden Lieferanten- und Preisvergleich zurückkehren.
4. Die Zuordnung ist auch direkt aus dem Einkaufsbereich erreichbar, ohne
   vorher einen Bestellfehler auslösen oder die Kalkulationsdatenbank öffnen
   zu müssen.

### Präzisierung: Lieferantenliste ohne weiteren Klick

Nach **Ja, Lieferanten auswählen** muss sich die tatsächliche Auswahlliste
der Lieferanten für den ersten noch offenen Artikel automatisch öffnen.
Der bisherige Tabellenfokus allein erfüllt diese Anforderung nicht. Das gilt
auch beim direkten Einstieg **Lieferant zuordnen** aus der Materialliste.
Der Dialog nennt den Artikel; die Auswahl betrifft ausschließlich diese
vorbelegte Zeile. Bereits gewählte Lieferanten oder Lieferantenartikel werden
nicht ersetzt. Abbrechen schließt die Auswahlliste und lässt die Zuordnung
weiter bedienbar, ohne sie sofort erneut zu öffnen. Bei mehreren Artikeln
bleibt die Zuordnung je Artikel getrennt. Erst **Zuordnen und Preise prüfen**
übernimmt die vollständigen Angaben und öffnet den bestehenden Kostenvergleich.

## Abgrenzung und Sicherheitsbedingungen

Eine fehlende Stammdatenverbindung darf keine Sackgasse sein. Die Zuordnung
eines Lieferantenartikels ist jedoch noch keine Bestellung oder Freigabe und
ändert keine bereits gespeicherten Angebots-, Technik- oder Bestellwerte.
Die ursprüngliche Auswahl des Bestellvorschlags muss vollständig erhalten
bleiben, einschließlich der bereits versorgten Artikel.

Der neue Dialog ergänzt Lieferantenartikel im Stamm. Den bewussten
Lieferanten-/Preiswechsel für einen konkreten Bedarf übernimmt anschließend
der vorhandene kontrollierte Lieferantendialog mit Kostenvergleich,
Änderungsprotokoll und erneuter Prüfung der unveränderten Materialbasis.
Mengen, Reservierungen, vorhandene Bestellungen und Freigaben werden durch
die reine Stammdatenzuordnung nicht umgeschrieben. Ein Bestellvorschlag wird
erst nach seiner ausdrücklichen Bestätigung erstellt.

Lieferantenartikelnummern werden nicht erfunden. Unternehmen, Produktzugriff,
gültige Lieferanten, Preis und bestehende Produkteinheit sind zu prüfen.
Der vorhandene Lieferantenimport kann bei der Synchronisierung von
Lieferantenartikeln Produkteinheiten setzen; der neue Einkaufsdialog muss
deshalb die tatsächliche Einheit erhalten und unpassende Zuordnungen ablehnen.

## Umsetzung und Prüfung

Teil des gebündelten Entwicklungspakets `19.0.5.157.1`, Ausgangscommit
`df7099f2f0f160de96355fb81158ced8bb28d499`, ausschließlich
`agent/leitfaden-gesamtstand`.

Der neue Dialog `sab.supplier.assignment.wizard` ersetzt den bisherigen
Abbruch vor dem Lieferantenvergleich. Er zeigt zunächst die konkrete Nachfrage
und öffnet nach **Ja, Lieferanten auswählen** die vorbelegten Artikel mit
Lieferantenauswahl, tatsächlicher Lieferantenartikelnummer und EK. Eine vorhandene
Zuordnung kann ausdrücklich gewählt werden. Produkt und Einheit sind geschützt.

**Zuordnen und Preise prüfen** legt neue Stammverbindungen an und öffnet
anschließend immer den bestehenden Kostenvergleich für alle ursprünglich
markierten Bedarfe. Es gibt keinen direkten Bestellweg an diesem Vergleich
vorbei. **Lieferant zuordnen** in der Gesamtmaterialliste beziehungsweise
**Lieferanten zuordnen** für mehrere markierte Artikel öffnet die gleiche
Zuordnung unmittelbar; dieser Einstieg kann auch vor der Einkaufsfreigabe
oder ohne aktuelle Bestellmenge verwendet werden.

Der Server prüft Rolle, Datensatzzugriff, Firma, unveränderte Quellauswahl,
Produkt, Einheit und Lieferant. Eine atomare Übernahme und Datensatzsperre
verhindern Teilanlagen und wiederholte Übernahme desselben Dialogs. Vorhandene
Lieferantenstammdaten werden nicht überschrieben. Die sechs bestehenden
SAB-Einheitencodes werden nur bei bereits passender nativer Einheit akzeptiert;
der Dialog korrigiert keine Produkteinheiten. Der neue interne Preisindikator
`sab_purchase_price_explicit` erhält einen ausdrücklich eingegebenen Nullpreis
auch bei späterer Synchronisierung. Historische Lieferantenartikel bleiben ohne
diesen Indikator bei ihrem bisherigen Verhalten.

Sieben neue und eine angepasste Odoo-Regression prüfen die Nachfrage ohne
Materialänderung, unmittelbare Zuordnung, Rückkehr zum vollständigen Vergleich,
Abbruch/ungültige Angaben, reine Einkaufsrechte ohne Verkaufsrechte, veraltete
Dialoge, geschützte Identitäten, Unternehmensgrenzen und Meter/Kilogramm mit
ausdrücklichem EK 0. Die vorhandenen Lieferantenregressionen bleiben erhalten.

Lokal sind Syntax und die unabhängigen Schnelltests bestanden. Der echte
Odoo-19-Community-Lauf auf einer eigenen frischen Testdatenbank bestand alle
219 ausgewählten Zielmethoden mit 0 Fehlern, einschließlich der neuen
Lieferantentests. Die Testdatenbank enthielt ausschließlich synthetische Daten.
GitHub Community und Odoo.sh-/Browserprüfung bleiben getrennte Nachweise;
aktueller Stand: [Buildstatus](BUILD_STATUS.md).

## Praktische Browserabnahme

### Ergänzung in 19.0.5.161.0

Die bisherige `default_focus`-Angabe am eingebetteten Lieferantenfeld öffnet
bei einem bereits gespeicherten Zuordnungswizard keine Lieferantenliste.
Der eigene FormController `sab_supplier_assignment_form` öffnet deshalb den
nativen Odoo-Auswahldialog, sobald die gespeicherte Zuordnung in `assign`
angezeigt wird. Das Verhalten ist nur an diese Wizardansicht gebunden.

Der Auswahlfilter verlangt einen aktiven Lieferanten mit aktivem Kontakt
derselben Firma oder einem firmenübergreifenden Kontakt. Vor dem Eintragen
wird der gewählte Datensatz unter den bestehenden Benutzerrechten nochmals
geprüft. Geschlossene oder inzwischen veränderte Dialoge übernehmen keine
verspätete Antwort. Der Lieferant wird ausschließlich in der betreffenden
Wizardzeile vorgemerkt. Keine automatische Speicherung, Stammzuordnung,
Freigabe oder Bestellung. Bei paginierten Listen bezieht sich die Suche auf
die aktuell geladene Seite; ein Hinweis erklärt gegebenenfalls den Seitenwechsel.

18 isolierte Frontendprüfungen der tatsächlichen Controllerimplementierung
mit Framework-/Service-Stubs sind erfolgreich. Sie prüfen insbesondere den
gespeicherten Dialog, den Wechsel `confirm → assign`, Abbruch ohne Wiederöffnung,
den nächsten Artikel mit ungespeicherten Eingaben, Firmenfilter, verspätete
Antworten und unveränderte Standardaktionen. Das ersetzt keine Browserprüfung.

### Prüfschritte

1. Im Einkauf mehrere Artikel markieren, davon mindestens einen ohne gültigen
   Lieferantenartikel, und den Bestellvorschlag aufrufen.
2. Nachfrage zeigt genau die fehlenden Artikel; Abbrechen beendet ohne Änderungen.
3. **Ja, Lieferanten auswählen** öffnet ab `19.0.5.161.0` unmittelbar die echte
   Lieferantenliste für den ersten offenen Artikel. Dessen Name steht im Titel.
   Kein weiterer Klick auf ein Tabellenfeld und kein Öffnen des Produktstamms
   ist nötig. Schließen lässt die Tabelle bedienbar; **Weiteren Lieferanten
   auswählen** öffnet die Liste erneut beziehungsweise für den nächsten Artikel.
4. Lieferant auswählen, tatsächliche Artikelnummer und EK eingeben. Bei mehreren
   Artikeln kann jeder einen anderen Lieferanten erhalten.
5. **Zuordnen und Preise prüfen** öffnet den gewohnten Vergleich mit allen vorher
   markierten Positionen. Erst dessen Bestätigung erzeugt Bestellvorschläge.
6. Den direkten Zuordnungsbutton ohne positive Bestellmenge und vor Einkaufsfreigabe
   prüfen; es entstehen dadurch keine Bedarfs-, Reservierungs- oder Belegänderungen.
