# Benutzerabnahme – priorisierte Korrekturen vom 10.12.2026

Verbindlicher Arbeitsbereich: ausschließlich `agent/leitfaden-gesamtstand`.
Ausgangs-SHA: `183463f638ff32ea529a35430a85ee2f020dc865`, Modul 19.0.5.177.4.
Neues Paket: 19.0.5.178.0, ausschließlich Layout, Regression und Dokumentation.
Die fünf Punkte haben Vorrang vor weiterer allgemeiner Roadmap-Arbeit.

## 1. Nachrichtenbereich und Formularbreite

Umgesetzt: zentrales Backend-SCSS-Asset für alle Odoo-Formularansichten,
auch die von SAB-P aufgerufenen Standardformulare (Projekt, Bestellung,
Wareneingang). Die Odoo-19-Formcompiler-Klassen
`o-mail-Form-chatter` und `o-mail-ChatterContainer` werden unabhängig
von Bildschirmbreite und seitlicher/unterer Position ausgeblendet.
Breitenbegrenzungen von Renderer, Sheet-Hintergrund und Sheet aufgehoben.
Normale Innenabstände bleiben bestehen. Die bereits vorhandene
angebotsbezogene SAB-P-Wiederverwendungsspalte behält ihre speziellen
Layoutregeln (Asset-Reihenfolge). Keine Änderung am Mail-Modell,
Nachrichtenbestand, Berechtigungen, Versandfunktionen oder Buchungen.
Eigenständiges Discuss und Portal werden nicht vom Backend-Formularselektor
erfasst. Chatter-exklusive manuelle Anhang-/Aktivitätsbedienung ist absichtlich
nicht mehr im Formular zugänglich; explizite Liefer-/Rechnungsbelegfelder,
Anhangsvorschau und Geschäftsbuttons bleiben unverändert.

Quelle der geprüften Selektoren: Odoo 19.0
`addons/mail/static/src/chatter/web/form_compiler.js`,
`form_renderer.scss` und `addons/web/static/src/views/form/form_controller.scss`.

Prüfung: lokaler Chromium-Test mit nachgebautem DOM und Original-Kandidaten-CSS
bei 1600 und 720 px: beide Anordnungen vorher sichtbar, danach verborgen,
volle Breite, normaler Innenabstand, E-Mail-Button, Datei-Input, eigenständige
Nachrichtenfläche, Anhangsvorschau und SAB-P-Wiederverwendungsfläche sichtbar.
Python-Syntaxprüfung der neuen Testdatei erfolgreich. Das ist kein echter
Odoo-Browser-/Rollen- oder SCSS-Bundle-Installationsnachweis.
Der neue CI-Test prüft die Backend-Asset-Registrierung; Chromium-Teil läuft
nur bei vorhandenen Python-Playwright- und Chromium-Installationen.
Ausgangs-SHA: GitHub Schnelltests 48518318187 und Community 48518318236
abgeschlossen/success. Neuer SHA: GitHub-CI und Odoo.sh separat prüfen.
Odoo.sh-Sitzung und Odoo-Laufzeit in diesem Lauf nicht verfügbar.

## 2. Aggregierte Lieferantenbestellung (offen)

Identische kompatible Artikel je Lieferant bereits beim Erzeugen in eine
Position zusammenfassen, auch über Projekt-/Schrankgrenzen. Preise, UoM,
Lieferkonditionen, Firma, Währung und Artikel-Ampel korrekt berücksichtigen.
Interne Mehrfachallokation mit Mengen und unveränderlicher Herkunft für
Wareneingang, Rückgabe, Projektkosten und Kommissionierung erhalten.
Beispiel P00128: 1SL1922A00 zweimal 1 Stück, Lieferanten-Art.-Nr. 1 bzw.
1SL1922A00; Quelle der Lieferantennummer prüfen. Keine internen Zuordnungen
auf dem Lieferantenbeleg. Der aktuelle Schreibschutz einer einzelnen
Bedarfsidentität darf nicht umgangen werden; explizite Mehrfachrelation
und Mengenbilanz mit nativen Regressionen einführen.

## 3. Wareneingang ohne Rechnungserstellung (offen)

Rechnung nur über Bestellung/Rechnungsbereich, weder Schaltfläche noch
automatische Rechnung durch Wareneingang. Native Rechnungszuordnung und
Drei-Wege-Abgleich erhalten. Die übermittelte Aufnahme WH/IN/00035 und
die gelesene Standard-Wareneingangsansicht zeigen keinen Rechnungsbutton;
alle effektiven Odoo-Ansichten, Legacy-Pfade und tatsächliche Buchung
separat prüfen, keinen bereits nicht vorhandenen Button erfinden.

## 4. Wareneingang, Restlieferung und Fehlerkorrektur (offen)

WH/IN/00035, Build 43729803: Status Bereit -> Abgebrochen, genaue Ursache
ohne Laufzeit-/Aktionslog unbekannt. Bestellung insgesamt je Artikel
anzeigen: bestellt, netto geliefert, offen, neue Menge, Status. Gelieferte
Zeilen ausgrauen und sperren, Filter nur offene, Teil-/Restlieferung ohne
Neubestellung, Überlieferung nur bewusst bestätigen, Fehlbuchungen nur
über autorisierte protokollierte Gegenbuchung mit Wiederöffnung der
Restmenge. Keine direkte Änderung abgeschlossener Bewegungen.
Regressionen: Nullmengen, Teil-/Restlieferungen, Wiederholung, Korrektur,
aggregierte Bestellposition, Lager/Projektwerte und Rollen.
Die bereits vorhandenen UoM- und Zuordnungslistentests bleiben bestehen.

## 5. Kundenlieferschein für fertige Schaltanlagen (offen)

Aktion im Projektbereich mit Auswahlfenster für eindeutig identifizierte
Schaltschränke/UVen, Sollmenge, fertig/freigegeben, bereits geliefert, offen,
auswählbare Liefermenge. Nur fertiggestellte, freigegebene offene Mengen
auswählbar, Entwürfe/Reservierungen berücksichtigen. Teil-/Sammellieferungen,
echte native Auslieferung, PDF mit Projekt-/Auftragsnummer, Kundenreferenz,
Lieferadresse, UV-Bezeichnung, Menge, Lieferscheinnummer und Datum.
Keine Komponenten oder Preise. Druck/Erstellung getrennt von tatsächlicher
Auslieferungsbuchung. Korrektur/Storno nachvollziehbar und Rollen-/Parallel-
transaktionsschutz. Test: UV1 fertig, UV2 unfertig, UV3 bereits geliefert,
zwei Teillieferungen und parallele Entwürfe.

Erst nach diesen fünf Punkten übrige Roadmap fortsetzen. Kein Zugriff auf
Produktivdaten, kein Merge nach main. Vollständige Abnahme noch offen.

## Teilpaket 19.0.5.178.1 – automatische Restlieferung

Odoo 19 stock.picking.button_validate kann bei „Keine Restlieferung“ bzw. einer Vorgangsart mit Einstellung Never cancel_backorder=True an die Lagerbuchung übergeben. Dann storniert stock.move._action_done offene Bewegungen bzw. erstellt keine Restbewegungen. Dies ist ein konkreter Quellcodepfad, **kein Nachweis** der Ursache von WH/IN/00035. SAB-P-Eingänge (incoming, keine Retoure, nicht abgeschlossen/storniert) werden aus dem Restlieferungsdialog herausgenommen und ihre tatsächliche Buchung erhält cancel_backorder=False. Normale Transfers, Retouren und globale Vorgangsarteinstellungen bleiben unverändert. Kein Eingriff in historische Buchungen oder Rechnungslogik. Drei vorhandene native Teilzugangsregressionen und der Bestell-/Rechnungstest wurden angepasst; der Sechserpack-Test erzwingt in isolierten Daten Never und prüft Erhalt der Restlieferung, ohne Konfigurationsänderung außerhalb der Testtransaktion. Teil-/Restzugänge müssen ohne Rechnung bleiben. Native CI und Odoo.sh/GUI noch offen. Isoliert fünf lokale Methodenkörperprüfungen erfolgreich (Scope, gemischte Recordsets, Kontextflag, geschützte und ungeschützte Vorgänge). Keine echte Odoo-Laufzeit in diesem Lauf. Punkt 4 bleibt insgesamt offen (Gesamtübersicht, Korrekturbuchung, Überlieferungen, Nullmenge und konkrete Fehlerursache); Punkt 3 bleibt bis effektiver Ansichts-/Rollenprüfung offen. Aggregation bleibt offen.


## 6. Angebotskalkulation: Breite (19.0.5.178.2)

Die Tabelle stand trotz nolabel in einem Odoo-Formular-Group mit Titel
Kalkulationspositionen. Die Group wurde ausschließlich um diese Tabelle
entfernt, durch einen direkt über der Tabelle stehenden Separator ersetzt
und der auf die alte Group zielende Vererbungs-XPath des Schaltschrankwidgets
angepasst. Der Feldinhalt einschließlich aller Spalten, Readonly- und
Editierregeln bleibt erhalten. Der funktionale Projektpositionen-Reuse-Panel
bleibt unverändert. Keine Änderung an Kalkulation, Lager, Bestellungen oder
Historie. Zwei isolierte XML-Regressionen und ein nativer Test in
TestSabSchematicSwitchboard für die effektive View, Widget und Panel ergänzt.
Ausgangs-SHA 7b743586950a1cda7407a1307be72c358339c8f4: beide GitHub-Workflows success
(48540145512 / 48540145119). Neue Laufzeit-/GUI-Abnahme offen.
Chromium lokal startbar, aber Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR;
kein authentifizierter Zugriff auf Build oder Logs. Git direkt nicht
auflösbar, GitHub-API verfügbar. Gezielter atomarer Commit mit HEAD-Prüfung.

## 7. Gesamtstücklistenmatrix und erneuter Aggregationsnachweis (offen)

P00130, Entwicklungsbuild 43741266: 1SL1920A00 viermal einzeln (UV1=1,
UV3=3), 1SL1921A00 einmal (UV1=1), 1SL1931A00 zweimal (UV1=1, UV3=1).
Bei gleichen Konditionen drei echte native Bestellzeilen mit Mengen 4, 1, 2.
Nicht nur die PDF-Anzeige ändern. Bestehende bestätigte Bestellungen
unverändert lassen. Mehrfachallokation, Ampel, Einkauf, Wareneingang,
Retouren, Storno, Mindestbestand, Kostenreferenzen, Rechnungsabgleich prüfen.

Aus freigegebenem auftragsbezogenem Materialstand dynamische Matrix:
eine Artikelzeile je identischer Artikel-/Einheitengruppe, links Pos.,
eindeutiges BMK, Gesamtmenge, Einheit, Artikelnummer/Text, Lieferant,
Bemerkung, Liefertermin, Fehlmenge, Bestellnummer; rechts dynamisch
NSHV/UV1/UV2 usw. mit Mengen. Summen einschließlich separat ausgewiesenem
unzugeordnetem Bedarf; mehrere Liefertermine und Bestellnummern transparent,
keine willkürliche Auswahl. Bestehende Einzelstücklisten und Herkunft
beibehalten; unveränderliche Angebotsbasis von aktuellen Technik- und
Einkaufsständen unterscheiden. Fixierte Artikelspalten bzw. horizontal
scrollbare Matrix; Excel-/Druckausgabe und Rollen prüfen.


## Teilpaket 19.0.5.178.3 – Nullmengen beim Wareneingang

Ausgangs-SHA e4aa0c77494ac582c9adf4f1ced29e521e8aead7; beide GitHub-Workflows success (48549917077 / 48549917171). Der konkrete GUI-Fall P00130, WH/IN/00035, Build 43741266 zeigt genau einen erledigten Wareneingang mit sichtbaren Nullmengen und weiterhin offenen Bestellmengen. Der tatsächliche historische Aktions-/Logpfad ist unbekannt. Odoo 19 stock.picking.button_validate prüft Nullmengen normalerweise, lässt aber skip_sanity_check zu; bei mehreren Pickings ist die native Prüfung nicht in jedem Fall streng je Picking. Bei Entwurfs-Pickings kann die native Validierung außerdem Nullmengen automatisch mit Bedarfsmengen befüllen. Vor der nativen Schaltflächenaktion und unmittelbar vor _action_done prüft SAB-P nun jeden offenen, nicht als Rückgabe angelegten eigenen Lieferanteneingang auf eine positive Menge. Ist eine Pick-Auswahl vorhanden, zählen nur positiv gepickte Bewegungszeilen; am endgültigen Buchungspunkt ausschließlich gepickte Zeilen. Native Teil-/Restlieferungsregel aus 178.1 unverändert, andere Transfers/Retouren unverändert. Keine historische Reparatur. Elf isolierte Prüfungen des Kandidaten-Methodenkörpers lokal erfolgreich und Python-Syntax des isolierten Kandidaten geprüft; zusätzlich ein statischer CI-Aufrufvertrag und zwei native Regressionen ergänzt. TestSabStandardReceiptSecurity jetzt ausdrücklich im Community-Testvollständigkeitsprüfer. Native Laufzeit und tatsächliche GUI-Abnahme ausstehend. Chromium lokal vorhanden, aber kein nutzbarer angemeldeter Odoo.sh-Zugang; direkte Netzwerkauflösung github.com/www.odoo.sh fehlgeschlagen, GitHub-API verfügbar. Der Befund beweist nicht, dass die historische Nullbuchung auf skip_sanity_check beruhte. Die Wiederherstellung fehlender Restpickings, explizite Korrektur, Übersicht und Überlieferungsdialog bleiben offen. Gemischte Entwurfs-Pickings mit einzelnen positiven und einzelnen Nullmengen separat prüfen; keine Aussage über deren vollständige Abnahme.

### Verbindliche Erweiterung Punkt 7

Dynamische Verteilermatrix als operative Technik-/Einkaufsmaske, nicht nur Export: direkte Artikelersetzung, Hinzufügen/Entfernen und Mengen je Verteiler, eindeutige Auswahl eines/aller betroffenen Schränke; zugrunde liegende Einzelstücklisten, Summen, Reservierungen und Fehlmengen konsistent aktualisieren. Unveränderliche Angebots-Netto-EK-Basis; Differenz je Artikel (Alt/Neu), Schrank und Gesamtprojekt, auch bei entfallenen/zusätzlichen Artikeln; unbekannte EK ausdrücklich kennzeichnen, nicht als Null ansetzen. Technikfreigabe direkt aus der Matrix; unveränderlicher freigegebener Technikstand. Einkauf optimiert dieselbe Matrix mit beiden Kostenreferenzen, ohne pauschale zweite technische Freigabe. Rollen, Protokoll und atomare Datenkonsistenz. Abnahme: Artikel in UV1 ersetzen, UV2 unverändert, Menge UV3 ändern, Kosten je Verteiler und gesamt, Freigabe aus Matrix, Einkauf ändert Artikel/Menge und sieht beide Deltas, Bestellung aggregiert mit Allokationen. Offen.

## 8. NTG-Zuschlag (offen)

GUI-Befund A26.0008-04, Build 43741266: Plantasche DIN A4 LV 1.1 und neu eingefügte NTG 1 jeweils VK 55,91. In den tatsächlich gelesenen Preisformeln von sab_offer_calculation_line.py und sab_offer_unit_rounding.py wird is_ntg nicht als Zuschlagsfaktor verwendet; sab_offer_project_price_binding.py hält bereits preisgebundene umnummerierte Zeilen ausdrücklich beim alten Preis und registriert diesen für den neuen Code. Das ist eine relevante Quellcode-Schwachstelle, aber noch keine vollständige Reproduktion des konkreten GUI-Falls. Vor Korrektur vorhandene fachliche NTG-Zuschlagsdefinition und gespeicherte Preisbindung zusammen prüfen; keine willkürliche Zuschlagshöhe, keine rückwirkende Neuverpreisung freigegebener Angebote. Test Haken an/aus/an, beide Angebotsarten und Rundungsregeln, Speichern/Reload, Kopie/Übernahme, Bauteil, Angebots-/Kundenpositionssummen. Keine zweite Technikfreigabe oder Änderung der EK-Basis. Offen.

## Teilpaket 19.0.5.178.4 – fehlenden Restwareneingang gezielt wiederherstellen

Ausgangs-SHA 664e51878c8d9f6730bef5c4e0bc5fbbe9398e49; beide GitHub-Workflows success (48561075217 / 48561075659). Native Odoo-19-Quellcodeprüfung: purchase_stock/models/purchase_order.py berechnet receipt_status='full', wenn alle vorhandenen Pickings done/cancel sind, unabhängig von qty_received. Der alte SAB-P-Upgrade-Repair schloss solche Bestellungen durch receipt_status != full sogar aus. Das erklärt den Widerspruch zwischen abgeschlossenem Wareneingang und offener Menge als konkreten Mechanismus; die historische Aktion in P00130 bleibt ungeklärt.

Neue gespeicherte Mengenlückenkennzeichnung und Filter: Bestellungen mit Restbedarf ohne offenes Picking bleiben im offenen SAB-P-Bestellbereich. Der Einkauf erhält in der Bestellung eine explizit bestätigte Aktion „Restwareneingang wiederherstellen“. Nur bestätigte SAB-P-Bestellungen der aktiven Firma, Einkaufs-/Systemrolle plus Schreibrecht. Unter Bestell-/Positionssperren aktuelle Historie prüfen, native _create_picking nur für eindeutige direkte einstufige Lieferanteneingänge ohne offene, verknüpfte oder Rückgabebewegungen; native Beschaffungsmenge muss zur gebuchten Menge passen. Überlieferung, abweichende Lagerwege und widersprüchliche Historie abweisen. Nach Erzeugung exakt erwartete Restmengen je Original-Bestellposition, ein neues offenes Picking, unveränderte historische Mengen und null neu erfasste Liefermenge prüfen; Abweichung rollt Aktion zurück. Keine zweite Bestellung, keine automatische Buchung, kein Belegabschluss, protokollierte Aktion. Wiederholung bei vorhandenem offenen Picking abweisen. Alter globaler Upgrade-Repair samt XML-Aufruf entfernt; keine automatische historische Massenkorrektur bei Modulupgrade.

Lokal Python-Syntax des Kandidaten und elf isolierte Methodenkörperprüfungen erfolgreich (Mengenvergleich, normale/geschlossene/fremde Bestellung, Restbedarf, Überlieferung, Retouren, offene Bewegungen, Mehrstufenwege). Kandidaten-Blob mit lokal geprüftem Git-Blob identisch: aad69e7a0a5ba188647798029f4066a850ed973d. Bestehenden historischen Löschfall auf neue explizite Aktion umgestellt, zwei native Regressionen ergänzt (Rollen, komplett abgebrochener Eingang, echte Teillieferung mit abgebrochenem Rest, Wiederholung, keine Rechnung/Bestandsänderung durch Wiederherstellung). Native CI/GUI und tatsächliche Paralleltransaktionen des neuen Pakets noch nachweisen. Lokales Chromium verfügbar; DNS für GitHub/Odoo.sh fehlgeschlagen, GitHub-API verfügbar; keine authentifizierte Odoo.sh-Sitzung, keine Logs. P00130 und Produktionsdaten nicht verändert. Keine automatische Wiederherstellung komplexer Lagerwege oder Retouren; fehlende Teilbewegungen bei gleichzeitig noch offenem Picking, Korrekturgegenbuchung, vollständige Mengenübersicht, Überlieferungsdialog, Aggregation und NTG bleiben offen. Punkt 4 nicht vollständig abgenommen.

## Teilpaket 19.0.5.178.5 – Schutz vor Sammelentfernung von Wareneingangspositionen

Ausgangs-SHA `95f2a92a6023dd2bba3c66da13bbdabb51dab72e`. Beide GitHub-Workflows dieser SHA abgeschlossen/success (48574546374 / 48574546544). Gelesene Logs: 543 isolierte Python-Tests, 65 JavaScript-Prüfungen, 268 echte Community-Odoo-Tests ohne Fehler, 5 PostgreSQL-Paralleltests erfolgreich. Die getrennte Mindestbestandsdiagnose reproduziert weiterhin zweimal 20 statt 15 Stück (bekannte offene Fehler, kein fachlicher Erfolg trotz grünem Workflow). Keine Odoo.sh-Statusmeldung am Commit. Direktes Git und Odoo.sh im aktuellen Container nicht per DNS erreichbar, lokaler Chromium ohne bestätigte Sitzung, kein lokales Odoo.

Konkreter Quellcodebefund: Der bestehende Schutz im `stock.picking.write` ersetzt einzelne DELETE/UNLINK-Befehle durch Mengen-Nullung, aber CLEAR/SET und Mehrfach-Recordsets konnten den Schutz umgehen. Der neue Guard sperrt nur destruktive Sammelbefehle auf offenen SAB-P-Lieferanteneingängen für tatsächliche Bestellpositionsbewegungen. Individuelles Löschen bleibt wie zuvor eine Nullung, gewöhnliche Mengenänderungen bleiben zulässig. Keine Änderung von abgeschlossenen Buchungen, globalen Vorgangsarten, Mindestbestand, Rechnungspfad oder Produktionsdaten. Keine pauschale Sperre für normale Transfers. Direkte interne `stock.move.unlink`-Pfade sind nicht Teil dieses Pakets.

Neun isolierte Methodenkörperprüfungen lokal erfolgreich; Syntax der isolierten Kandidatenmethode und Testdatei geprüft. Zwei native Regressionen ergänzt: CLEAR/SET für beide Bewegungsfelder, und drei synthetische Bestellpositionen mit 4/1/2, Teillieferung 2/0/1, Nullzeile per DELETE, anschließende Restlieferung 2/1/1 sowie keine Eingangsrechnung. Der zweite Test erzeugt drei native Bestellzeilen manuell; er beweist ausdrücklich noch nicht die Aggregation aus sieben Materialbedarfen. Native Tests des neuen Commits, Odoo.sh und GUI erst nach tatsächlichem Lauf nachgewiesen. Punkt 4 bleibt offen (Überlieferung, Korrekturbuchung, Übersicht und komplexe Lagerwege), Punkt 2/7 Aggregation und Punkt 8 NTG weiterhin offen.

## Teilpaket 19.0.5.178.6 – native CI-Fehler der Wareneingangsregression

Ausgangs-SHA `5019e65d6e1759cb2202d309b9cf8edc3e03ee85`; Schnelltests 48598428101 success, Community 48598427585 failure. Tatsächlich gelesener Job 149337503665: 0 failed, 3 error(s) of 270 tests. Zwei Subtests versuchten das in der konkreten Odoo-19-Community-Registry nicht vorhandene Feld `move_ids_without_package` zu schreiben (KeyError). Der Dreiartikeltest scheiterte bereits bei der Anlage der zweiten Bestellzeile mit PostgreSQL NotNullViolation für `purchase_order_line.name`; die Warenbuchung wurde in diesem Test nicht erreicht. Ursache des leeren Namens auf der kopierten Produktfixture nicht abschließend nachgewiesen.

Korrektur: Guard und Normalisierung greifen ausschließlich auf registrierte Felder zu; unbekannte Felder bleiben der nativen ORM-Validierung überlassen. Die nativen CLEAR/SET-Subtests prüfen alle tatsächlich vorhandenen Bewegungsfelder, insbesondere weiterhin `move_ids`. Dreiartikeltest verwendet einzeln explizit neu angelegte benannte Produkte und deren Namen als Bestellzeilentext statt Produktkopien. Alle fachlichen Mengen-, Restlieferungs- und Rechnungsassertionen unverändert. Kein Eingriff in native Bestellzeilenpflichtfelder oder historische Buchungen. Zehn isolierte Prüfungen des Kandidaten-Methodenkörpers erfolgreich, Syntax des isolierten Methodenausschnitts und Testskripts geprüft; neue Legacy-Feld-Regression scheitert mit altem Methodenkörper. Keine lokale Odoo-Laufzeit. Direkter Git- und Odoo.sh-DNS-Zugriff fehlgeschlagen, GitHub-API verfügbar, keine bestätigte authentifizierte Sitzung oder Odoo.sh-Logs. Parallele frühere Entwicklungsautomation deaktiviert laut Aufgabenübersicht. Native CI und GUI des Kandidaten bleiben offen. Aggregation, NTG, Gegenbuchung und vollständige Übersicht weiterhin offen. Keine Produktiv-/Testhistorien geändert.

## Teilpaket 19.0.5.178.7 – Bestellpositionsbezogene Wareneingangsübersicht

Ausgangs-SHA `1acbfddafe27f4e82b8187163c8ccf333332361b`: GitHub Schnelltests 48613826203 und Community 48613826371 abgeschlossen/success. Gelesene Logs: 553 isolierte Python-Tests, 270 reguläre Odoo-Tests (alle gestarteten Methoden, 0 Fehler), fünf PostgreSQL-Paralleltests erfolgreich. Die getrennten Mindestbestands-Solltests schlagen weiterhin beide mit 20 statt 15 fehl. Kein verfügbarer authentifizierter Odoo.sh-Zugang (DNS), kein lokales Odoo.
Bestätigte SAB-P-Bestellungen erhalten die schreibgeschützte Aktion Wareneingangsübersicht, mit bestellter Menge, nativer kaufmännischer Netto-Empfangsmenge in Bestelleinheit, offener Menge und Status. Vollständig gelieferte Positionen ausgegraut, überlieferte rot, Filter nur offene Mengen. Kein neues Bestell-, Lager- oder Rechnungsobjekt, keine neuen Rechte, keine Änderung historischer Bewegungen. Nur abgeleitete gespeicherte Anzeigefelder; native Buchung bleibt der bestehende Weg. Einheitenvergleich über Odoo-UoM. Keine Aggregation unterschiedlicher Zeilen; physische Retouren ohne kaufmännische Anpassung sind nicht mit qty_received gleichzusetzen. Erfassung neuer Liefermengen direkt in dieser Übersicht, gemeinsame Artikelaggregation, Gegenbuchungen, physischer Retourenabgleich und GUI-/Rollenabnahme bleiben offen. Lokal: zehn isolierte Compute-Fälle sowie Syntax der neuen Methodenkörper und XML-Teilstück geprüft, nicht die gesamte Suite. Eine native Regression in TestSabStandardReceiptSecurity ergänzt, Ausführung in CI offen. Keine historische oder produktive Buchung.

## Teilpaket 19.0.5.178.8 – Operativer Einstieg in den Wareneingang aus der Übersicht

Ausgangs-SHA `f784dc786c54212579fbc39f525a726a1afd3a12`: Schnelltests 48621981675 und Community 48621981673 success. Gelesene Joblogs 149422426993 und 149422429544: 553 isolierte Python-Tests im Lauf, 271 native Odoo-Tests ohne Fehler, 5 PostgreSQL-Paralleltests erfolgreich. Die getrennten Mindestbestands-Solltests schlagen weiterhin beide mit 20 statt 15 fehl; kein Abnahmenachweis. Parallelaufgabe „SAB-P laufende Entwicklung“ in der Aufgabenübersicht deaktiviert. Kein lokaler vollständiger Checkout oder Odoo-Runtime; SHA-basierte isolierte Bearbeitung. Direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen; Chromium vorhanden, keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Logs bestätigt.

Offene Bestellpositionen erhalten eine Aktion zum Öffnen ausschließlich tatsächlich zugeordneter offener Lieferanteneingänge. Einzelner Eingang öffnet direkt im nativen Formular, mehrere als begrenzte Liste; das schreibgeschützte Übersichtskontextflag blockiert die native Eingabe nicht. Bereits gelieferte Positionen, fremde Firmen, fehlende Rechte, Retouren und abgeschlossene Bewegungen werden nicht als buchbare Eingänge angeboten. Bei fehlendem Restwareneingang ist die explizite bestätigte bestehende, transaktionsgeschützte Wiederherstellung direkt aus der Übersicht erreichbar; keine automatische Reparatur, keine Lagerbuchung und keine Rechnung durch die Aktion. Zusätzlicher Savepoint um Wiederherstellung und Aktionsprüfung. Zehn isolierte Tests der tatsächlichen neuen Methodenkörper lokal bestanden, Python-Syntax der Ausschnitte geprüft; zwei echte Odoo-Regressionen ergänzt, native CI des Kandidaten und GUI noch offen. Direkte Mengeneingabe innerhalb der Übersicht, Korrekturgegenbuchung, partiell fehlende Bewegungen bei noch offenem anderem Picking, Bestellaggregation und NTG bleiben offen. P00130 und historische Buchungen nicht verändert.

## Teilpaket 19.0.5.178.9 – Lieferanten-Bestellzeilentext ohne interne Zuordnung

Ausgangs-SHA `12eaed5ea53f9ee591197c7807797f249f02491d`: Schnelltests 48632666649 und Community 48632666418 abgeschlossen/success. Gelesene Joblogs 149460505186 und 149460505555: 563 isolierte Python-Tests (1 übersprungen), 273 native Odoo-Tests ohne Fehler und fünf PostgreSQL-Paralleltests erfolgreich. Die getrennten Mindestbestands-Solltests schlagen weiterhin beide mit 20 statt 15 fehl. Kein Commit-Status von Odoo.sh. Direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen; lokaler Chromium vorhanden, kein bestätigter authentifizierter Browser/Logzugriff, kein lokales Odoo.

Konkreter Quellcodebefund zu Punkt 2/7: der operative native Bestellerzeuger in sab_odoo_purchase_bridge_runtime.py schrieb die internen Projekt- und Schrankreferenzen mit dem Präfix „Zuordnung:“ in purchase.order.line.name. Der Versanddokumentadapter verwendet diesen Text. Bei neu erzeugten Bestellzeilen wird der Zuordnungszusatz nun nicht mehr angehängt. Die Zuordnung in sab_purchase_requirement_id, den verwandten Schrankfeldern und Bestellkopfrelationen bleibt unverändert. Die explizit gewählte Lieferantenartikelnummer wird wie bisher übernommen; fehlende Nummer wird nicht erfunden, führende Nullen bleiben erhalten. Keine Änderung der Artikelstammdaten, der Preis-/Mengenlogik, der Bestellungshistorie oder des Auftragsursprungsfeldes.

Drei isolierte Prüfungen des aus dem Quellcode übernommenen Beschreibungsausschnitts lokal: alle drei schlagen vor der Korrektur wegen der enthaltenen internen Zuordnung fehl; danach 3/3 erfolgreich. Syntax des isolierten Ausschnitts und der Testdatei geprüft. Die isolierte Testdatei im Repository extrahiert den tatsächlichen Methodenausschnitt per AST. Die vorhandene native Regression test_requirement_creates_real_odoo_purchase_order prüft zusätzlich den sichtbaren Artikeltext, Lieferantenartikelnummer, Supplierinfo und fortbestehende relationale Zuordnung. Native CI des neuen Kandidaten, tatsächliches PDF, E-Mail, Bestellkopf-Herkunft und mögliche andere Lieferantenbelegpfade separat nachweisen; kein vollständiger Nachweis für sämtliche Belege. Der widersprüchliche historische Lieferantencode in P00128 bleibt ungeklärt, kein automatisches Umdeuten. Die Bestellaggregation bleibt offen: der operative Erzeuger erstellt pro Bedarf weiterhin eine Bestellzeile, und die singuläre Bedarfsrelation wird von Lager-/Ampel-/Historienpfaden verwendet. Keine blinde Zusammenfassung. Wareneingangs-Korrektur, NTG, Mindestbestand und Matrix bleiben offen.

## Teilpaket 19.0.5.178.10 – Fehlende einzelne Wareneingangsbewegung

Ausgangs-SHA `ebbd2e6122bab56304d84437fa9a59964b53322b`: Schnelltests 48645240574 und Community 48645240606 success. Gelesene Joblogs 149505416156 und 149505415392: 566 isolierte Python-Tests (1 übersprungen), 273 reguläre native Odoo-Tests ohne Fehler, 5 PostgreSQL-Paralleltests erfolgreich. Zwei separate Mindestbestands-Solltests weiterhin 20 statt 15. Odoo.sh-Commitstatus leer; direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen, lokaler Chromium ohne bestätigte Sitzung, kein lokales Odoo.

Konkreter Quellcodebefund: bisher unterdrückt bereits irgendein offenes Picking das Bestell-Recovery-Flag, auch wenn eine andere offene Bestellposition gar keine offene Bewegung besitzt. Der neue Flag prüft pro Bestellposition; die Übersicht trennt Öffnen und Wiederherstellen je Zeile. Die bestehende explizite Wiederherstellung unterstützt nun zusätzlich genau einen noch offenen direkten Lieferanteneingang ohne erfassten Lieferschein und ohne gepickte Bewegungen. Die native Erzeugung darf nur fehlende Positionen ergänzen; vorhandene offene Mengen müssen vollständig zum Netto-Rest passen. NOWAIT-Sperren auf Bestell-, Picking-, Bewegungs- und Detailzeilen; Sollmengen, alte Bewegungszustände/-mengen/-details und unveränderte empfangene Mengen prüfen, bei Abweichung Savepoint-Rollback. Keine automatische Buchung, keine Rechnung, keine rückwirkende Änderung historischer Bewegungen. Komplexe Lagerwege, Retouren, mehrere offene Pickings, bereits erfasste Eingänge und nur teilweise fehlende Bewegungen derselben Bestellzeile werden weiterhin abgelehnt. Zehn lokale isolierte Prüfungen der Kandidaten-Methodenkörper erfolgreich; echte neue Odoo-Regression in TestSabStandardReceiptSecurity ergänzt, native CI des Kandidaten und GUI noch offen. Kein vollständiger Checkout oder Odoo.sh-Nachweis. Aggregation, direkte Mengeneingabe, Gegenbuchung, NTG und Matrix weiterhin offen. Keine Änderung an P00130.

## Teilpaket 19.0.5.178.11 – Rollenprüfung am finalen Buchungspunkt

Ausgangs-SHA `27e1ff6bb5059124d777e93a7f860e70eab6659f`. Beide GitHub-Workflows success (48657464662 / 48657464877). Gelesene Joblogs 149549077615 und 149549078556: 570 isolierte Python-Tests (1 übersprungen), 274 reguläre native Odoo-Tests ohne Fehler einschließlich test_recover_missing_line_with_other_open_receipt_move, 5 PostgreSQL-Paralleltests erfolgreich. Beide gesonderten Mindestbestands-Solltests weiterhin 20 statt 15. Odoo.sh-Commitstatus leer, direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen, lokales Chromium vorhanden, kein bestätigter authentifizierter Browser/Logzugriff und kein lokales Odoo.

Die bestehende Rollenprüfung in sab_odoo_receipt_security_fix.py lag ausschließlich in button_validate, nicht in der abschließenden stock.picking._action_done-Kette. Die bisherige Prüfung wird jetzt gemeinsam an beiden Grenzen ausgeführt. Nur offene SAB-P-Wareneingänge und Lieferantenrücksendungen im bestehenden Geltungsbereich werden geprüft; Lager/Einkauf und echte Superuser-Berechtigung bleiben zugelassen. Gemischte Recordsets werden vor der nativen Buchung abgewiesen, normale Transfers und abgeschlossene Vorgänge behalten ihr Verhalten. Keine neuen ACL, keine Änderung von Lagerbewegungen oder Bestellmengen. Der Befund beweist keinen öffentlich erreichbaren RPC-Bypass. Vier isolierte Tests mit mehreren Subfällen lokal bestanden, vier negative Subfälle reproduzieren das Fehlen der Prüfung im alten isolierten Modell. Python-Syntax der isolierten Kandidatendateien und des nativen Testausschnitts geprüft. Native Regression: Freigaberolle ohne Lager/Einkauf darf auch am finalen Buchungspunkt nicht buchen; unveränderte Bestellmenge, kein neuer Eingang, keine Rechnung; anschließend erlaubte Lagerbuchung. Native CI des Kandidaten und GUI-/Rollenabnahme offen.

NTG-Quellcodeabgleich: sale_order.py und res_config_settings.py enthalten einen gespeicherten Planungszuschlag (sab_planning_surcharge_factor), aber die tatsächlich gelesenen Preisformeln enthalten keinen ausdrücklichen NTG-Faktor. Eine Gleichsetzung mit dem Planungszuschlag ist nicht fachlich belegt. Keine willkürliche Änderung der Projektpreisbindung oder der historischen Preise. Die eindeutige Zuschlagsregel und sichere Änderung der Entwurfsbindung bleiben offen. Aggregation, direkte Mengenbearbeitung, Überlieferungsfreigabe, Gegenbuchung, Matrix und Lieferschein weiter offen. Keine Produktivdaten oder historischen Testbelege verändert.

## Teilpaket 19.0.5.178.12 – Geschäftskonditionen beim Zusammenführen

Ausgangs-SHA `1388aa350af2e05f1a1b9a450b6d5928ac072d68`. Beide GitHub-Workflows success (48667081902 / 48667081928); gelesene Joblogs 149582970546 / 149582970022: 574 isolierte Python-Tests (1 übersprungen), 275 reguläre native Tests ohne Fehler, einschließlich test_final_booking_boundary_requires_receipt_role, 5 PostgreSQL-Paralleltests erfolgreich. Beide gesonderten Mindestbestands-Solltests weiterhin 20 statt 15. Odoo.sh-Commitstatus leer; direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen, lokales Chromium ohne bestätigten Login oder Logs, keine lokale Odoo-Laufzeit.

Punkt 2, konkreter Codebefund: sab_purchase_bulk_and_merge.py gruppierte Entwürfe nur nach Partner, Firma, Währung, Vorgangstyp und Lieferadresse. Beim Verschieben der Zeilen auf einen anderen Bestellkopf konnten dessen Zahlungsbedingungen, Steuerposition, Incoterm, Lieferantenreferenz oder Konditionstext an die Stelle der ursprünglichen Konditionen treten. Die Gruppierung und erneute Prüfung nach bestehender Kopfsperre berücksichtigen jetzt zusätzlich SAB-P-Lieferant, payment_term_id, fiscal_position_id, incoterm_id, optional incoterm_location, partner_ref und das echte Odoo-19-Feld note. Verschiedene Schlüssel bleiben getrennt; gleiche bleiben zusammenführbar. Keine automatische Harmonisierung, keine Änderung historischer Belege; versendete RFQs werden weiterhin nicht innerhalb derselben Gruppe zusammengeführt. Liefertermine der Zeilen und die bisherige Behandlung der RFQ-Kopffrist bleiben unverändert.

Isolierte Regression des tatsächlichen Modellcodes: 8/8 Tests nach Korrektur; 8 fehlgeschlagene Subfälle vor Korrektur. Python-Syntax beider lokal identisch zum Ausgangsblob gelesenen Kandidatendateien und des nativen Testausschnitts geprüft. Zwei native Regressionen ergänzt: fünf tatsächlich unterschiedliche Geschäftskonditionen lassen beide Bestellentwürfe inklusive Mitgliedschaftsrevision unverändert; identische Konditionen erhalten alle Zeilen und Beträge bei Zusammenführung. Native CI und GUI des Kandidaten noch nicht nachgewiesen.

**Nicht mit Artikelaggregation verwechseln:** action_create_standard_purchase_orders im Runtime-Modell erzeugt weiterhin je Bedarf einen Command.create mit sab_purchase_requirement_id. Die Bestell-, Lager- und Rechnungsbrücke verwendet einzelne Many2one-Bezüge; die Stock-Move-Zuordnung, Netto-Empfangsberechnung, Rücksendungen, Storno-/Unlink-Schutz, Ampel und Rechnungsbezüge müssen auf mengenbezogene Mehrfachallokationen umgestellt und gemeinsam getestet werden. Kein behaupteter 7→3-Nachweis. Lieferantenartikelnummer P00128 ohne Stamm-/Belegdaten nicht verifiziert. Keine historische oder produktive Datenänderung.


## 11.12.2026 – Lieferantenbeleg und native Aggregationsdiagnose (19.0.5.178.13)

Ausgangs-SHA `8f7dc9bc9d55cf4fed5f2e6aeb159113235d96b5`. GitHub-Workflows 48676129843 und 48676129825 abgeschlossen/success; gelesene Logs: 577 isolierte Python-Tests (1 übersprungen), 277 reguläre native Odoo-Tests ohne Fehler, 5 PostgreSQL-Paralleltests erfolgreich. Beide Mindestbestands-Solltests weiter 20 statt 15. Odoo.sh-Status nicht vorhanden; direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen, lokaler Chromium ohne bestätigte Sitzung, kein lokales Odoo.

Konkreter Quellcodebefund: Der alte Lieferantenreport sab_purchase_order_report.xml enthielt Projektkopf und Projektspalte, die geerbte Beschaffungspaket-Ansicht zusätzlich Materialanforderung und Verteiler. Der Lieferantendruck entfernt diese Zuordnungen, erhält Artikelnummer, Menge, Einheit, Preis, Liefertermin und Gesamtsumme; die installierte View-ID bleibt erhalten. Keine Änderung gespeicherter Belege oder Zuordnungen; ein erneuter Ausdruck historischer Altbelege nutzt allerdings die korrigierte Vorlage. Zwei echte native HTML-Renderregressionen ergänzt (Altbeleg und native Anfrage/Bestellung), keine externe E-Mail. PDF/GUI und tatsächliche Ausführung noch offen.

Die separate native 7→3-Diagnose erzeugt synthetische UV1/UV3-Stücklisten und sieben echte Bedarfe, verwendet die reale Bestellerzeugung, prüft 4/1/2 Stück, Netto 255,90 EUR, Lieferantenartikelnummern, unveränderte Quellbezüge und keine Rechnung. Erst anschließend verlangt sie drei native purchase.order.line. Der separate CI-Logprüfer akzeptiert ausschließlich einen tatsächlich nachgewiesenen 7-statt-3-Assertionfehler als KNOWN_FAIL, niemals als fachlichen Erfolg; Fixture-/andere Fehler führen zu einem roten Workflow. Sechs lokale isolierte Tests des Logprüfers sowie Python-Syntax der neuen Testausschnitte erfolgreich. Neue native CI noch ausstehend. Die Aggregation selbst und Mehrfachallokation, Teil-/Restwareneingang auf aggregierten Positionen, Matrix, NTG, Gegenbuchung und Mindestbestand bleiben offen. Keine historische oder produktive Datenänderung.

## 11.12.2026 – QWeb-Einheitenanzeige im Lieferantenbeleg (19.0.5.178.14)

Ausgangs-SHA `652c54c2585d52408c3c6daa7242137f06a51c1d`. Schnelltests 48686531189 success (Job 149650655570: 583 Python-Tests, 1 übersprungen). Community 48686531136 failure (Job 149650655230): 0 Failures, 1 Error von 279 Tests. Tatsächlicher Fehler in test_supplier_document_render_has_no_internal_allocations, Template sab_project.report_sab_purchase_order, QWeb-Pfad tbody/tr/td[5]/span: TypeError: 'function' object is not iterable. Die gesonderten PostgreSQL-, Mindestbestands- und Aggregationsdiagnosen wurden in diesem Lauf wegen des vorherigen Fehlers nicht erreicht. Frühere Mindestbestandsbefunde bleiben offen und sind kein neuer Nachweis.

Die alte Ausgabe versuchte, die interne Selection-Metadatenfunktion des verwandten Feldes unit wie eine Liste zu behandeln. Die Lieferantenreport-Vorlage verwendet jetzt Odoos nativen t-field-Selection-Konverter für line.unit. Der Odoo-19-Quellcode (ir_qweb_fields.py, IrQwebFieldSelection.record_to_html) bestätigt den vorgesehenen Weg über get_description(env) und sprachabhängige Labels. Keine Änderung von Mengen, Stammdaten, Preisen, internen Zuordnungen oder der Druckspaltenstruktur. Die bestehende native Renderregression wird nicht abgeschwächt und prüft zusätzlich die tatsächliche Einheitenbezeichnung gegen fields_get. Drei lokale XML-Strukturregressionen auf dem per Blob-SHA abgeglichenen Original: 2 Fehler vor Korrektur, 3/3 bestanden nach Korrektur; Syntax der isolierten Testdatei geprüft. Kein lokaler QWeb-/Odoo-Laufzeitnachweis.

Direkter Git-DNS-Zugriff fehlgeschlagen, lokaler Chromium gestartet, Navigation zu Odoo.sh mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen; keine bestätigte authentifizierte Sitzung, Build-ID oder Logs. GitHub-API erreichbar, Odoo.sh-Commitstatus leer. Isolierter SHA-basierter Kandidat, kein vollständiger Checkout. Offener PR #1 bleibt unangetastet, kein Merge/Force-Push. Native CI des neuen Kandidaten, PDF/GUI und 7→3-Aggregation bleiben offen. Keine historische oder produktive Datenänderung.


### 11.12.2026 – 19.0.5.178.15: operative Liefermengenerfassung

Ausgangs-SHA `504b1d3817353d827f7e3745e72671d6caad111b`. Bestellkopf und Wareneingangsübersicht öffnen einen echten transienten Odoo-Dialog mit Bestellt/Netto erhalten/Offen/Neue Liefermenge/Status, initial 0, abgeschlossene Zeilen grau und gesperrt. Lieferscheinnummer und Datum erforderlich. Der Dialog verwendet ausschließlich die native Validierung eines offenen direkten Eingangs, mit erneutem Mengen-/Zuordnungsabgleich, geordneten NOWAIT-Zeilensperren, Abbruch bei veraltetem Stand, Überlieferung oder Null-Gesamtmenge. Nach der Buchung werden neue Nettoeingänge, verbleibende Bewegungsmengen und unveränderte Rechnungszuordnung geprüft; bei Abweichung Rollback. Keine neue Bestellung, kein Eingriff in historische Bewegungen. Nur Einkaufsrolle für diesen Bestellungsdialog; Lagerrolle behält den nativen Wareneingang. Mehrere Eingänge, Tracking, abweichende Einheiten, komplexe Lagerwege oder Überlieferung bleiben bewusst im nativen Ablauf; explizite Rückbuchung und automatisierte Korrekturabnahme noch offen.

Lokale Prüfung: 7 isolierte Mengentests am Original-Quelltext, Python-Syntax der neuen Dateien/Testmethoden und 3 XML-Strukturprüfungen erfolgreich. Drei native Regressionen ergänzt (Teil-/Restlieferung, Null/Überlieferung/Rolle, veralteter Dialog, Projektzuordnung); Ausführung erst in neuer Community-CI nachgewiesen. Ausgangscommit: beide Workflows erfolgreich, 279 reguläre Odoo-Tests und 5 PostgreSQL-Paralleltests, separate Aggregationsdiagnose weiterhin 7 statt 3 und beide Mindestbestandsdiagnosen 20 statt 15. Odoo.sh-Browser gestartet, Navigation ERR_BLOCKED_BY_ADMINISTRATOR; keine Anmeldung, Build-ID oder Protokolle nachgewiesen. Lokaler Odoo/PostgreSQL fehlt; kein direktes Git wegen DNS, SHA-basierter isolierter Arbeitsbaum via GitHub. Kein Merge, kein Produktivzugriff. Nächster Schritt: native Tests auswerten, bei Erfolg GUI/Rollenabnahme und operative Mehrfachallokation; NTG-Preisregel weiterhin nicht verifiziert.

## 11.12.2026 – 19.0.5.178.16: native CI-Fixture der Liefermengenerfassung

Ausgangs-SHA `2bb9c9d343a683be0dabb1d41b6f115f3db02f43`. Schnelltests [48702618072](https://github.com/spreyer-prog/sab-p/actions/runs/48702618072) success; Community [48702618112](https://github.com/spreyer-prog/sab-p/actions/runs/48702618112) failure. Tatsächlich gelesenes Joblog 149705709599: 0 failed, 1 error(s) of 282 tests. TestSabStandardReceiptSecurity.test_receipt_entry_mixed_partial_rest_and_duplicate bricht bei der synthetischen Bestellanlage ab, bevor der Dialog gebucht wird: die beiden per product.product.copy erzeugten Varianten liefern im INSERT keinen Artikelnamen, keine Produkt-ID und keine Einheit; NOT NULL auf purchase_order_line.name. Derselbe Testaufbau mit Kopien war schon früher problematisch. Jetzt wie im bestehenden erfolgreichen Dreiartikel-Wareneingangstest zwei eigenständige benannte Lagerartikel explizit erzeugen, Name, Einheit und drei unterschiedliche IDs vor Bestellanlage prüfen. Mengen, Preise, Rollen und sämtliche nachfolgenden Teil-/Restlieferungs-, Sperr-, Duplikat- und Rechnungsassertionen unverändert. Kein Eingriff in Buchungslogik, historische Daten oder Produktivdaten. Lokaler Syntaxcheck des geänderten isolierten Methodenausschnitts und zwei Fixture-Prüfungen mit Testdoubles erfolgreich; kein nativer Lauf lokal. Keine Aussage über die noch nicht erreichte Buchung im fehlerhaften Test. Nachgelagerte PostgreSQL-/Mindestbestands-/Aggregationsdiagnosen dieses fehlgeschlagenen Laufs wurden nicht erreicht; frühere Befunde 7 statt 3 und 20 statt 15 bleiben offen. GitHub-API verfügbar, direktes Git und Odoo.sh per DNS nicht erreichbar, Chromium headless gestartet, Navigation ohne DOM-Ergebnis innerhalb 15 s, keine authentifizierte Sitzung, keine Build-ID/Logs; kein lokales Odoo/psql. GitHub-Odoo.sh-Status des Ausgangscommits leer. Offenen PR #1 nicht verändert. Neue native CI, Odoo.sh und GUI/Rollenabnahme noch offen.


## 11.12.2026 – 19.0.5.178.17: bewusst bestätigte Überlieferung im Erfassungsdialog

Ausgangs-SHA `f4c1f55e452c28869f666cb45b2ca388b9a05e8e`. Ausgangs-CI tatsächlich gelesen: [Schnelltests 48708592564](https://github.com/spreyer-prog/sab-p/actions/runs/48708592564) und [Community 48708592602](https://github.com/spreyer-prog/sab-p/actions/runs/48708592602) abgeschlossen/success. 593 isolierte Python-Tests (1 übersprungen), 282 native Tests ohne Failures/Errors, fünf PostgreSQL-Paralleltests erfolgreich. Die korrigierte Dreiartikel-Teil-/Restlieferungsregression und Rollen-/Null-/Überlieferungsablehnung wurden tatsächlich gestartet und liefen fehlerfrei. Separate native Diagnosen weiterhin rot: Aggregation 7 statt 3, Mindestbestand Batch und sequenziell 20 statt 15. Keine vollständige Abnahme.

Neues operatives Teilpaket Punkt 4: je offene Zeile wird eine Übermenge angezeigt und rot hervorgehoben; jede überlieferte Zeile braucht eine explizite Bestätigung. Neue Mengeneingabe setzt die UI-Bestätigung zurück. Ohne Bestätigung, bei vollständig gelieferter Zeile, unzulässiger Einheit, Null-Gesamtmenge oder veraltetem Dialog bleibt die Buchung gesperrt. Die bestehenden Transaktionssperren, native Buchung, Restmengen-/Rechnungsprüfung bleiben aktiv; neue zusätzliche Nachbedingung verhindert Änderung der bestellten Mengen. Erfolgreich gebuchte Überlieferung erhält eine interne Notiz mit Benutzer (nativer Autor), Artikel, offener Menge, gelieferter Menge und Übermenge. Keine Änderung der historischen Belege oder globalen Lagerkonfiguration. Eingeschränkt auf bisherigen einfachen direkten Wareneingang; komplexe Lagerwege, nicht vergleichbare Einheiten und bereits abgeschlossene Positionen werden nicht neu geöffnet. Native Standardmaske selbst nicht geändert.

Lokal 13 isolierte Mengentests am Kandidaten-Funktionskörper erfolgreich (6 neue); Syntax der isolierten Funktion, Tests und neuen Feldmethoden sowie XML-Teilstück geprüft. Zwei neue echte Odoo-Regressionen ergänzt: bestätigte Überlieferung mit Null-Restartikel, unveränderte Bestellmenge, kein Rechnungseintrag, interner Autor, geschlossene Zeile und Restbuchung; projektbezogene Überlieferung mit begrenzter Reservierung, freiem Überschuss, EK/Lagerzuordnung und unveränderter Angebots-/Technikbasis. Native Ausführung des neuen Commits und tatsächliche GUI/Rollenabnahme noch offen.

GitHub-API verfügbar; direkter Checkout nicht möglich (DNS), isolierter SHA-basierter Kandidat. Chromium gestartet, Navigation zur angeforderten Odoo.sh-Branch-URL mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log gelesen. Kein lokales Odoo/PostgreSQL. GitHub-Statusliste für Odoo.sh auf Ausgangs-SHA leer. Bestehenden PR #1 nicht verändert, kein Merge/Force-Push/Produktivzugriff. Nächste Priorität weiterhin operative Mehrfachallokation/Bestellaggregation, Gegenbuchung und native Überlieferungsregression; Mindestbestand und NTG-Zuschlagsregel offen.


## 11.12.2026 – Serverseitige Überlieferungsbestätigung (19.0.5.178.18)

Ausgangs-SHA `41331e040eb3f3542c4a48054c39b391b7c91f50`. Tatsächlich gelesene CI: Schnelltests [48716982227](https://github.com/spreyer-prog/sab-p/actions/runs/48716982227) und Community [48716982305](https://github.com/spreyer-prog/sab-p/actions/runs/48716982305) success; 599 isolierte Python-Tests (1 übersprungen), 284 native Odoo-Tests ohne Fehler, 5 PostgreSQL-Paralleltests erfolgreich. Neue Überlieferungsfälle einschließlich Projektbedarf/Restartikel wurden ausgeführt. Separate Diagnosen weiterhin rot: 7 statt 3 Bestellzeilen und beide Mindestbestandsfälle 20 statt 15.

Konkreter Quellcodebefund: Die Bestätigung wurde bisher nur durch @api.onchange beim Wechsel der Liefermenge zurückgesetzt. ORM/RPC-Schreibvorgänge führen onchange nicht aus; eine bestehende Bestätigung konnte dadurch für eine geänderte Liefermenge fortbestehen. Der persistente transiente Positionsschreibpfad verwirft die alte Bestätigung bei Schreibvorgängen auf Menge oder Zuordnung, sofern die neue Bestätigung nicht ausdrücklich im selben Schreibvorgang übergeben wird. Keine Änderung der nativen Buchungslogik, der Berechtigungen oder historischer Daten. Sechs lokale isolierte Tests des Kandidaten-Methodenkörpers sowie Syntaxprüfung des lokalen Methodenausschnitts und Testharness erfolgreich; kein nativer Odoo-Lauf lokal. Bestehende echte Überlieferungsregression erweitert: alte Bestätigung nach ORM-Mengenänderung weg, Buchung verweigert ohne Mengen-/Lieferschein-/Rechnungsänderung; neue explizite Bestätigung gemeinsam mit Menge erlaubt, anschließende bisherige Restmengen-/Auditprüfungen unverändert. Neue CI und GUI noch offen. Das Paket behebt nicht die fehlende Mehrfachallokation, Korrekturgegenbuchung oder Mindestbestandsplanung.

Direkte Git-/Odoo.sh-Verbindung per DNS nicht erreichbar, Chromium headless ohne bestätigten Zugriff auf die Branchseite, kein lokales Odoo/psql. GitHub-API verfügbar, Odoo.sh-Status des Ausgangscommits leer, keine Build-ID/Logs. Isolierter SHA-basierter Kandidat, kein vollständiger Checkout. Offener PR #1 unangetastet; kein Merge/Force-Push/Produktivzugriff. Nächste Priorität: operative Mehrfachallokation und 7→3-Regressionsnachweis, nicht weitere rein kosmetische Pakete. Keine vollständige Abnahme.


## 11.12.2026 – Restwareneingang nach abgeschlossener Retoure (19.0.5.178.19)

Ausgangs-SHA `1e9e63c8ab6be490956ee9815464835a040593b6`. Ausgangs-CI: Schnelltests 48724576062 success, 605 Tests (1 übersprungen); Community 48724576057 success, 284 reguläre native Tests ohne Fehler. Tatsächlich gelesene Logs: separate Mindestbestandsdiagnosen beide 20 statt 15, Aggregation 7 statt 3 weiterhin rot. Keine neue Gesamtfreigabe.

Quellcodebefund: die vorhandene Restwareneingangsaktion verweigert bisher pauschal jede Bewegung mit Retourenursprung oder zugehöriger Bewegungskette, selbst wenn eine native, bestellmengenwirksame Retoure die Netto-Liefermenge eindeutig reduziert. Neu: direkte abgeschlossene Retouren mit to_refund, eindeutigem ursprünglichem Zugang, identischem Produkt/Bestellpositionslink/Firma und direktem Lagerweg werden über den bereits vorhandenen nativen Historienadapter abgeglichen; unvollständige Rückverknüpfungen, offene oder nicht bestellmengenwirksame Retouren und komplexe Wege bleiben gesperrt. Die scoped Vollständigkeitszählung liefert keine fremden Datensätze. Vorhandene Bestell-/Picking-/Bewegungssperren, Nachbedingungen und Savepoint-Rollback bleiben bestehen; zusätzliche historische Relationen, Bestellmengen und Rechnungsidentitäten werden verglichen. Wiederherstellung erzeugt ausschließlich fehlende native Restbewegungen, keine Buchung oder neue Bestellung.

Neun isolierte Methodenkörperprüfungen und Python-Syntax des lokalen Methodenausschnitts bestanden. Vorhandener echter Projekt-Retourentest erweitert: offene Retoure abweisen, 6 erhalten → 2 zurück → 4 netto und reserviert → 2 Restwareneingang ohne Buchung, Wiederholung abweisen, 2 Ersatzartikel buchen → 6 netto und reserviert, keine Rechnung, alte Bewegungen unverändert. Native Ausführung des neuen Commits noch nicht bestätigt. Kein vollständiger Checkout oder Odoo/psql lokal; GitHub-API verfügbar, direkter Git/Odoo.sh-DNS fehlgeschlagen, Chromium headless ohne bestätigte Anmeldung/Buildseite. Keine Odoo.sh-Logs. PR unangetastet, kein Merge/Force-Push/Produktivzugriff. Kein automatischer Korrekturbutton oder automatisches Wiederöffnen beim Retourenabschluss; explizite bestehende Aktion erst nach abgeschlossener Retoure. Aggregation, Matrix, Mindestbestand und NTG bleiben offen.


## 19.0.5.178.20 – Korrektur tatsächlicher Schnelltestfehler

178.19 Schnelltests 48731803885: Python-Syntax erfolgreich, 614 isolierte Tests, 9 Errors und 1 Skip. Tatsächlicher Fehler: ältere isolierte Scope-Test-Doubles besitzen die neue Methode `_sab_validate_recovery_moves` nicht. Kein Fehlernachweis des nativen Retourenpfades. Die Test-Doubles führen jetzt zusätzlich den echten AST-Methodenkörper aus und bilden Recordset-Operationen sowie den scoped Retourenzähler nach. Alle fachlichen Assertions unverändert; ungültiger Retourenursprung weiterhin explizit abgewiesen. Lokal 24/24 kombinierte isolierte Methodenprüfungen erfolgreich (15 bestehende + 9 neue); keine Änderung an produktiven Modellen. Native CI 178.19 noch in Arbeit, neue CI und GUI offen.


## Verbindliche zusätzliche Benutzerpunkte vom 11.12.2026 (9–13)

Die Reihenfolge der offenen Punkte ist freigestellt; alle müssen vollständig abgenommen werden. Keine Kleinpakete als Ersatz für die operative Gesamtfunktion.

- 9/12: Beschaffungs-Dashboard als Paketliste und Projektübersicht ohne Überlagerungen; Projektnummer, Name/Kunde bzw. MA-Nr., Verteilerzahl, Kommissionierungszuständigkeit, Materialstatus und Aktionen sichtbar. Paket 19.0.5.178.21 siehe [Listenlayout](OVERVIEW_LIST_LAYOUT_19.0.5.178.21.md), native GUI-Abnahme offen.
- 10: direkte verbindliche Bestellfreigabe durch berechtigte Freigeber aus draft/sent/to approve, keine separate Vorlage oder Auslösen-Schaltfläche; Rollen, Ampel, Prüfgates, Audit, Versandtrennung und native Lagerbewegungen erhalten.
- 11/4: separate Buchungsmaske nur für netto offene Mengen, vollständig gelieferte Positionen nur in der Gesamtübersicht; Jetzt geliefert vs. Bereits erhalten unterscheiden. Dynamische Voll-/Teilbuchung, Nullsperre, reversible Ausblendung, Wiederherstellung einzelner/aller Positionen, keine destruktive Löschung; Verfügbarkeitsprüfung beim Lieferanteneingang ausblenden, Retoure erst nach Buchung; Backorders, Retouren und Korrekturgegenbuchung durchgängig prüfen.
- 13: manuelle Bestellartikel benötigen explizit Lagerartikel, interne Projektmehrkosten oder zusätzlich abrechenbarer NTG; bei Projektmaterial Projekt und Verteiler bestimmen. Lagerartikel in frei verfügbaren nativen Bestand, keine falschen Projektkosten. Bei NTG das zugehörige Angebot als Entwurf kopieren bzw. passenden offenen Nachtragsentwurf verwenden; Produktvorschläge aus exakten Kalkulationsartikel-Komponenten, Menge/Einheit/EK/Arbeitszeit/VK, explizite Auswahl oder manuelle Kalkulation, NTG im richtigen Verteiler. Keine zweite Materialbestellung, kein Kundenversand oder automatische Beauftragung. Ursprüngliches Angebot in Positionen und Preisen schützen, sichtbaren bidirektionalen Revisionsvermerk ergänzen. Projekt und Rechnungsworkflow müssen letzte verbindliche (nicht bloß technisch bearbeitete) Vertragsbasis inklusive genehmigter Nachträge verwenden, alte Angebote gegen Doppelabrechnung sperren, bereits fakturierte Mengen/Abschläge anrechnen. Offene Nachträge vor Schlussrechnung ausdrücklich entscheiden. Keine historische Änderung, Regressionen für Teilwareneingang, Kosten, Rollen, Revisionen, Parallelität und Abrechnung erforderlich. Operativ noch offen.


## 19.0.5.178.22 – Buchungsmaske nur offene Mengen
Punkte 4/11: offener Liefermengendialog, Restmengen vorbelegt, Voll-/Teilaktionen mit erneuter serverseitiger Prüfung, Nullsetzung und Wiederherstellung ohne Buchung. Abgeschlossene Zeilen nur in vollständiger Übersicht/Snapshot, nicht als Eingabe. [Nachweis und Grenzen](RECEIPT_OPEN_ENTRY_19.0.5.178.22.md). Native CI und GUI offen; keine historische Änderung.

## 19.0.5.178.23 – direkte Bestellfreigabe (Punkt 10)
Der operative Formularweg ist jetzt direkt aus Entwurf, gesendeter Anfrage oder alter ausstehender Freigabe vorgesehen. Die redundanten Vorlage-/Auslöseaktionen (einschließlich irreführender Listenaktion „Bestellungen erzeugen“) wurden entfernt. Der serverseitige Freigabepfad führt Bestätigungs-, Analytik- und Artikelgruppenprüfung aus, sichert den Bestellkopf und behandelt abgeschlossene/stornierte SAB-P-Belege nicht erneut. Normale Einkäufer behalten Vorbereitung, Anfragen, Lieferantenzusammenführung und Versand, jedoch keine Freigabeberechtigung. Alte programmatische Vorlagen bleiben aus Kompatibilitätsgründen erreichbar; keine vorgelagerte Vorlage mehr als Voraussetzung der Bedienung. [Paketnachweis](DIRECT_PURCHASE_APPROVAL_19.0.5.178.23.md). Native CI und Odoo.sh-/GUI-Abnahme offen.

## 19.0.5.178.24 – Freigabe-Leerprüfung und reversible Nullsetzung im Wareneingang
Tatsächlicher roter Community-Lauf 48767583834 (1 Fehler von 287 Tests: leere Direktfreigabe nicht gesperrt). Operative positive Artikelprüfung an beiden Übergängen, gesamte Vorprüfung vor Nebenwirkungen. Einzelnes Zurückstellen/Wiederherstellen im Liefermengendialog ohne Lageränderung; zurückgestellte Zeilen ausgegraut, serverseitig gegen positive Menge gesichert. Native Verfügbarkeitsaktion nur bei SAB-P-Eingängen ausblenden; native Retourenregel bereits auf done begrenzt. Sieben plus fünf isolierte lokale Prüfungen erfolgreich. Neue CI/Odoo.sh/GUI noch offen. [Nachweis](PURCHASE_APPROVAL_AND_RECEIPT_SKIP_19.0.5.178.24.md).


## 19.0.5.178.25 – Projektzuordnung bei Ersatzlieferung
Punkte 4/11/13: Neue Projektzuordnungslisten berücksichtigen gebuchte, eindeutig verknüpfte Lieferantenretouren mit protokollierter Reservierungsfreigabe; keine historische Änderung. Alter Methodenkörper 5 Fehler von 12 isolierten Fällen, neuer 12/12 erfolgreich. Native Regression für Rückgabe und zwei Ersatz-Teilbuchungen ergänzt; CI/GUI offen. Ausgangs-SHA Community 289 Tests erfolgreich, bekannte Sollproben Aggregation 7 statt 3 und Mindestbestand 20 statt 15 weiterhin rot. [Nachweis](RECEIPT_RETURN_PROJECT_ASSIGNMENT_19.0.5.178.25.md).


## 19.0.5.178.26 – dynamische Materialmatrix und direkter Einstieg
[Nachweis und offene Abnahme](MATERIAL_MATRIX_19.0.5.178.26.md). Auftrags-/Projektaktion, dynamische Schrankspalten, getrennte EK-Referenzen sowie vorhandene Bearbeitungs- und Freigabeaktionen angebunden. Direkte Zellenbearbeitung, vollständige Spalten, Bestellaggregation, native CI und GUI/Rollenabnahme bleiben offen.

## 19.0.5.178.27 – Material-EK je Verteiler und gesamt
[Nachweis und offene Abnahme](MATERIAL_MATRIX_COSTS_19.0.5.178.27.md). Operative Kostenübersicht in Auftrags-/Paketmatrix, verbindliche und optionale Kosten getrennt, individuelle bekannte Technikreferenzen und unbekannte Preise korrekt ausgewiesen. Native CI und GUI des Kandidaten, direkte Matrixbearbeitung, Bestellaggregation, NTG und Mindestbestand offen. Keine historische oder produktive Datenänderung.

## 19.0.5.178.28 – Beschaffungsspalten in der Materialmatrix
[Nachweis und offene Abnahme](MATERIAL_MATRIX_PROCUREMENT_19.0.5.178.28.md). Artikelnummer, Lieferant, Liefertermine mit Bestellreferenz, Fehlmenge und Bestellnummern in der vorhandenen Auftrags-/Paketmatrix aus echten Zuordnungen; keine Buchungs-/Mengenänderung oder Rechteerweiterung. 14 isolierte Prüfungen bestanden; native CI/GUI, direkte Zellenbearbeitung, Aggregation und NTG offen.


## 19.0.5.178.30 – Excel-Export der Materialmatrix
[Nachweis und offene Abnahme](MATERIAL_MATRIX_EXPORT_19.0.5.178.30.md). Downloadaktion in Auftrags-/Projektmatrix und aktiver Einkaufs-Gesamtstückliste; echte XLSX mit dynamischen Spalten, Kosten-/Beschaffungsreferenzen, numerischen Mengen/gerundeten EK und Textschutz. Keine neue Mengenberechnung oder Buchung, keine Rechteerweiterung. Vier isolierte XLSX-Prüfungen bestanden; native CI, HTTP-/Rollen-/GUI-Abnahme und praktische Druckausgabe offen. Aggregation, direkte Zellenbearbeitung und NTG bleiben offen.

## 19.0.5.178.31 – direkte Bearbeitungseinstiege aus der Materialmatrix
[Nachweis und offene Abnahme](MATERIAL_MATRIX_DIRECT_EDIT_19.0.5.178.31.md). Technische Mengen verlinken auf die jeweiligen Originalpositionen, Ergänzung mit expliziter Verteilerauswahl, Einkauf-Artikel/Lieferant auf vorhandene Dialoge. Keine neue Mengen-/Buchungslogik, Inline-Editierung und GUI/CI offen. Ausgangs-CI erfolgreich, separate Aggregations- und Mindestbestandsproben weiter rot.

## Paket 19.0.5.178.32 – direkter Ergänzungsdialog in der Matrix

[Nachweis und offene Abnahme](MATERIAL_MATRIX_ZERO_CELL_19.0.5.178.32.md). Roter nativer Ausgangstest 48853499736: Reihenfolge der identischen Verteiler-IDs; stabile Auswahlreihenfolge hergestellt. Nullzelle eines aktuellen Artikels öffnet einen ausdrücklich zu speichernden technischen Ergänzungsdialog mit exakter Verteiler- und Produktidentität; keine fremden Preis-/LV-/Ursprungswerte übernommen. Lokale isolierte Aktions-/Renderer-/Node-Prüfungen erfolgreich. Native neue CI und GUI offen; keine Aussage über Bestellaggregation, Mindestbestand, NTG oder Revisionsabrechnung als gelöst.

### NTG 19.0.5.178.34
Vorhandener Angebotsfaktor jetzt für neue Zeilen in beiden Rundungswegen und Vorschau berücksichtigt; alte Preise bleiben geschützt. Gebundene Entwurfszeilen können noch nicht per Haken umklassifiziert werden. Keine vollständige Abnahme. [Nachweis](NTG_PRICE_FACTOR_19.0.5.178.34.md).


### 12.12.2026 – 19.0.5.178.35: Operative native Mindestbestandsauffüllung (Teilumfang)

Gemeinsamer Auffüllrest beim nativen Bestellvorschlag im belegten direkten Ein-Lager-Fall ohne Lagerhistorie. Offene RFQs und vollständig offene direkte Zugänge berücksichtigt, manuelle Mengen unverändert. Bestehende Historie und mehrdeutige Lagerwege für automatische Auffüllung gesperrt. 10 isolierte Tests erfolgreich; native CI, Teilwareneingang/Retouren, volle Transaktionsabdeckung, GUI und Gesamtfreigabe offen. Details: [docs/MINIMUM_STOCK_NATIVE_ORDERING_19.0.5.178.35.md](MINIMUM_STOCK_NATIVE_ORDERING_19.0.5.178.35.md).


### 12.12.2026 – 19.0.5.178.36: Mindestbestand bei vollständig retournierter nativer Fremdbestellung

Ausgang 178.35: Community 304 Tests, PostgreSQL 5 Tests, beide separat ausgeführten Mindestbestandsproben PASS (15 statt 20); Aggregationsprobe weiterhin 7 statt 3. Ab 178.36 müssen die beiden zuvor erfolgreichen Mindestbestandsproben zwingend bestehen. Im unverändert leeren und geprüften direkten Lagerumfang wird ein vollständig retournierter, nicht SAB-P-bedarfgebundener nativer Einkauf nur bei tatsächlich offenen, vollständig abgeglichenen Ersatzbewegungen angerechnet. Kein positiver Nettobestand, keine SAB-P-Historie, keine Änderung alter Buchungen. 7 isolierte Kandidatenprüfungen erfolgreich; neue native Regression und CI-/Odoo.sh-/GUI-Abnahme offen. [Nachweis](MINIMUM_STOCK_FULL_RETURN_19.0.5.178.36.md).


### 12.12.2026 – 19.0.5.178.38: Abgeglichene Vollzugänge und freier Überschuss

Ausgang 178.37: Community 306 native Tests, PostgreSQL 5 Tests, beide verpflichtenden Mindestbestandsproben PASS; native Aggregationsprobe weiterhin 7 statt 3. Gemeinsame operative Auffüllung berücksichtigt im direkt abgeglichenen Ein-Lager-Fall nun vollständige projektgebundene Zugänge und den tatsächlich freien physischen Überschuss nach allen belegten Projektreservierungen. Offene Restbewegungen werden getrennt und nicht doppelt gezählt. Nullmengen nach gemeinsamer Neuberechnung erzeugen keine Bestellung. Keine automatische neue Projektreservierung, keine historische Buchungsänderung. Bei ungedeckten nicht disponierten Bedarfen und freiem Bestand, gebundenen Retouren, Kommissionierung oder nicht abgeglichener Historie weiterhin sichere Sperre. Neun isolierte lokale Funktionsausschnitt-Prüfungen erfolgreich; vier neue native Regressionen ergänzt, neue CI/GUI/Odoo.sh noch offen. [Nachweis](MINIMUM_STOCK_VERIFIED_FREE_RECEIPTS_19.0.5.178.38.md).

### 12.12.2026 – 19.0.5.178.39: Exakte Lieferantenartikel im nativen Bestellvorschlag

Ausgang 178.38: 310 native Tests ohne Fehler, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS; 7→3-Aggregationsprobe weiterhin rot. Die tatsächliche Bestellerzeugung prüft gewählte Lieferantenartikel vor Nebenwirkungen auf aktive, aktuell gültige, produktgenaue Identität und vorhandene Artikelnummer. Lieferantenbeschreibung ohne geerbten Fremdlieferantenkontext, exakte Nummer der gewählten Zuordnung. Acht isolierte lokale Prüfungen erfolgreich, zwei neue native Regressionen und bestehender Auswahltest erweitert. Neue CI, Odoo.sh und GUI offen; keine historische Änderung, keine operative Aggregation. [Nachweis](NATIVE_SUPPLIER_ARTICLE_19.0.5.178.39.md).

Version `19.0.5.178.40`: roter Schnelltest 48927736161 (drei AttributeErrors der bisherigen isolierten Beschreibungsharness) korrigiert. Tatsächlicher Helper im Test gebunden, drei bisherige Erwartungswerte unverändert, Vorprüfung weiter verbindlich. 11 lokale Ausschnitt-/Harness-Tests bestanden. Neue CI offen; keine Abnahme. [Nachweis](NATIVE_SUPPLIER_ARTICLE_19.0.5.178.39.md).


### 12.12.2026 – 19.0.5.178.41: Projektübersicht in Bedarfseinheiten

Operative Umrechnung nativer Bestell-/Empfangsmengen in der vorhandenen Projektübersicht, bei Pack-/Rolleneinheit direkte Auswertung der nach Odoo-Empfangslogik zählenden Bewegungen statt gerundeter Packanzeige. Projekt-EK-Fortschritt korrigiert, keine Lager- oder Historienänderung. 15 isolierte lokale Funktionsprüfungen bestanden; zwei native Regressionen ergänzt; neue CI, Odoo.sh, Rollen-/GUI-Abnahme und Aggregation offen. [Nachweis](PROJECT_PROCUREMENT_UOM_19.0.5.178.41.md).

### 12.12.2026 – 19.0.5.178.42: Materialidentität und Bedarfseinheiten

Native Bestellpositionen mit Materialzuordnung prüfen Artikel und kompatible Einheit bei Anlage/Änderung und im Freigabe-Preflight. Die Materialbedarfsliste und das Formular zeigen Bestell-/Nettoempfangsmengen in Bedarfseinheiten mit expliziter Fehleranzeige bei inkonsistenter Historie; native Rechnungsmenge bleibt in klar beschrifteter Bestelleinheit. 11 isolierte Prüfungen bestanden; native Regressionen ergänzt; neue CI, Odoo.sh und GUI offen. Ausgang 178.41: 314 native Tests und zwei Mindestbestandsproben erfolgreich, Aggregation weiterhin 7 statt 3. Keine historische Änderung, keine operative Aggregation. [Nachweis](NATIVE_MATERIAL_VALIDATION_19.0.5.178.42.md).


### 12.12.2026 – 19.0.5.178.43: Direkte Freigabe markierter Bestellungen

Der verbliebene native RPC-Einstieg action_sab_direct_order hat bisher zuerst Bestellköpfe zusammengeführt und dann den überholten Vorlageschritt ausgeführt. Er nutzt jetzt den bestehenden direkten Freigabeweg für die gesamte Auswahl ohne Zusammenführung, mit Kopf-/Mitgliedschaftssperre, Rechte-/Ampelprüfung, vollständiger Vorprüfung und idempotenter Buchung. Die Listenaktion ist für Bestellfreigeber und Administratoren sichtbar. Keine automatische E-Mail. Zwei native Regressionen ergänzt; CI/GUI/Odoo.sh des Kandidaten noch nicht nachgewiesen. Keine Aggregation oder historische Datenänderung. [Nachweis](DIRECT_BULK_APPROVAL_19.0.5.178.43.md).


### 12.12.2026 – 19.0.5.178.44: Projektübersicht bei ausgeblendeter Statusspalte

Ausgang 178.43: 317 reguläre native Odoo-Tests, 5 PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich; separate Aggregation weiterhin 7 statt 3. Tatsächlicher Chromium-Fehler bei ausgeblendeter optionaler Statusspalte reproduziert (1600/900 px); Layoutselektoren an obligatorische Projektidentitäten gebunden. Beschaffungs-Dashboard: Projekt-Nr./Name vor MA-Nr., redundanter Paketname optional. 2 lokale Browser-Testmethoden mit Kandidat erfolgreich; native View-Regression ergänzt. Keine Geschäftslogikänderung, kein Odoo.sh-/GUI-Abnahmenachweis, neue CI offen. [Nachweis](OVERVIEW_OPTIONAL_COLUMNS_19.0.5.178.44.md).

### 12.12.2026 – 19.0.5.178.45: Artikel-Ampel und Einheits-EK in der Materialmatrix

Operative Auftrags- und Einkaufs-Gesamtstücklistenmatrix zeigt aktuelle Artikel-Ampel mit gelber Bestellgrenze in Produktreferenzeinheit sowie Angebots-/Technikmengen und drei mengen­gewichtete Netto-EK je Einheit (vier Dezimalstellen); XLSX übernimmt diese Spalten numerisch bzw. als Regeltext. Keine Ampelfreigabe durch die Anzeige, keine historische oder produktive Datenänderung. Acht isolierte lokale Prüfungen erfolgreich (vier Helper- und vier Render-/XLSX-Rundlaufprüfungen mit dem Kandidatencode); zusätzliche native Regressionen ergänzt, native Integration noch offen. Ausgang 178.44: 318 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben bestanden; native Aggregation weiterhin 7 statt 3. Neue CI, Odoo.sh und GUI offen. [Nachweis](MATERIAL_MATRIX_RULE_UNIT_COST_19.0.5.178.45.md).

### 12.12.2026 – 19.0.5.178.46: Tatsächliche Projektmenge im Wareneingang

Neu gebuchte, projektgebundene Wareneingänge erhalten auf dem vorhandenen SAB-Lagerzugangsereignis einen unveränderlichen Nachweis der tatsächlich neu reservierten Projektmenge (maximal gelieferte Menge). Die operative Projektzuordnungsliste nutzt auch einen nachgewiesenen Nullwert; historisch vorhandene Listen und Lagerwerte bleiben unverändert. Zwei native Regressionen für 2 bzw. 6 bereits aus Altbestand reservierte Stück ergänzt, echte CI des Kandidaten noch offen. Elf isolierte lokale Methodenprüfungen erfolgreich; kein Odoo.sh-/GUI-Nachweis. Native Aggregation weiterhin offen (Ausgangsprobe 7 statt 3). [Nachweis](RECEIPT_ASSIGNMENT_EVIDENCE_19.0.5.178.46.md).


### 12.12.2026 – 19.0.5.178.47: Retouren aus freiem und projektreserviertem Wareneingang

Ausgang 178.46: beide GitHub-Workflows success; 320 native Odoo-Tests, 5 PostgreSQL-Tests, 763 von 766 isolierten Python-Tests bestanden (3 übersprungen). Native Aggregationsprobe weiterhin 7 statt 3. Neue direkte Retouren nutzen den unveränderlichen Wareneingangssplit: nachgewiesenen freien Anteil zuerst, projektgebundenen Rest erst danach und unter Berücksichtigung vorheriger Rückgaben. Keine erneute Reservierungsfreigabe bei Wiederholung eines gebuchten Rückgabeereignisses. Lieferantenretouren sind keine Fertigungsentnahmen; neue Rückgabeentnahme ohne Projektkostenzuordnung, Projektbezug über Ursprungsbewegung und Freigabeereignis. Vorhandene Transaktionssperre auf projektgebundene native Buchungen mit Lager erweitert. Historische Buchungen bleiben unverändert, bei fehlendem Altbeleg bleibt die bisherige Zuordnungsregel bestehen. 12 isolierte Prüfungen des tatsächlichen Kandidaten-Retourencodes bestanden; zwei davon reproduzieren das Fehlverhalten der Ausgangsdatei. Zwei zusätzliche native Regressionen ergänzt; CI/GUI/Odoo.sh noch offen. [Nachweis](RETURN_PROJECT_ALLOCATION_19.0.5.178.47.md).

### 12.12.2026 – 19.0.5.178.48: Native Lagerbewegungen erhalten die interne Materialzuordnung

Ausgang 178.47: 322 native Odoo-Tests, 5 PostgreSQL-Tests, beide Mindestbestandsproben und Schnelltests erfolgreich; Aggregationsdiagnose weiterhin 7 statt 3. Native Odoo-Merge-/Split-Hooks bewahren Bedarf, Projekt, Paket und Schrank; vollständige Kommissionierungsereignispaare sind bei Wiederholung terminal, widersprüchliche Paare bleiben gesperrt. 19 isolierte lokale Prüfungen bestanden, zwei neue native Regressionen ergänzt; CI/GUI/Odoo.sh des neuen Commits separat prüfen. Keine Änderung der Buchungshistorie oder Bestellaggregation. [Nachweis](STOCK_MOVE_ASSIGNMENT_19.0.5.178.48.md).

### 12.12.2026 – 19.0.5.178.49 – Wareneingang in exakter Lagereinheit

Operativer Buchungsdialog verwendet die gemeinsame native Mengenberechnung in Lagereinheit statt gerundeter Verpackungsmengen; Umrechnung bei nativer Buchung, serverseitiger Identitäts-/Mengenabgleich, Restmengen-/Rechnungsprüfung und bestehende Schutzmechanismen bleiben aktiv. 25 isolierte lokale Methoden-/Regressionstests bestanden (10 neue); zwei neue native Odoo-Testfälle für Sechserpack und Meterrolle ergänzt, neue CI noch gesondert zu prüfen. Ausgangs-SHA 9b027cc3: 324 native Tests fehlerfrei, Mindestbestandsproben PASS, Aggregation weiterhin 7 statt 3. Odoo.sh/GUI nicht nachgewiesen. Keine vollständige Abnahme. Details: [Paketnachweis](RECEIPT_ENTRY_STOCK_UNITS_19.0.5.178.49.md).


### 12.12.2026 – 19.0.5.178.50: Drei-Wege-Abgleich in konsistenten Einheiten und je Bestellposition

Ausgang 178.49 (e8a3f19c74c1514143753d7863048d1b6e0367ac): GitHub-Schnelltests erfolgreich (807 Python-Tests, 3 übersprungen; JavaScript erfolgreich); Community-Integration 48983222676 erfolgreich, native Logs 326 Tests ohne Fehler, fünf PostgreSQL-Tests, beide Mindestbestandsproben PASS, native Aggregationsdiagnose weiterhin 7 statt 3. Eingangsrechnung vergleicht jetzt je Bestellposition die Summe der Zeilen desselben Belegs, exakte netto empfangene Mengen in der Produktreferenzeinheit sowie rabattierten Netto-EK in der Bestelleinheit und Bestellwährung. Unterschiedliche Bestellpositionen bleiben getrennt. 10 isolierte lokale Regressionen erfolgreich, drei davon reproduzieren das Fehlverhalten der Ausgangsmethoden; zwei neue native Odoo-Testmethoden ergänzt. Neue CI und GUI/Odoo.sh noch separat prüfen. Keine Änderung historischer Buchungen. Noch keine native Bestellaggregation, kein kumulierter Abgleich über mehrere Rechnungen, keine vollständige Abnahme. Details: [Paketnachweis](THREE_WAY_NATIVE_UNITS_19.0.5.178.50.md).

### 12.12.2026 – 19.0.5.178.51: Kumulativer Drei-Wege-Abgleich

Ausgang 178.50: 328 native Odoo-Tests, 5 PostgreSQL-Tests, beide Mindestbestandsproben erfolgreich; Aggregation weiterhin 7 statt 3. Operativer manueller Buchungsweg berücksichtigt andere gebuchte Rechnungen/Gutschriften je Bestellposition und gleichartige ausgewählte Entwürfe im Buchungsstapel, mit bestehendem Firma/Produkt-Transaktionszaun und erweitertem Freigabefingerprint. 11 isolierte Historienprüfungen und sechs Mengenentscheidungsfälle lokal erfolgreich, kombinierte CI- und native Regressionen ergänzt. Neue CI, alternative Buchungspfade, Paralleltest und GUI/Odoo.sh noch offen. Keine historische Änderung und keine native Aggregation. [Nachweis](THREE_WAY_CUMULATIVE_19.0.5.178.51.md).

### 12.12.2026 – 19.0.5.178.52: Nativer Rechnungsbuchungseinstieg

Ausgang 178.51: 330 native Odoo-Tests, 5 PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich, separate Aggregationsdiagnose weiterhin 7 statt 3. Der vorhandene kumulative Drei-Wege-Abgleich läuft am nativen _post-Einstieg einschließlich fälliger automatischer Belege; Freigabemetadaten sind nicht direkt schreibbar. Zehn isolierte Kandidatenprüfungen erfolgreich, zwei native Regressionen ergänzt. Neue CI, Odoo.sh/GUI sowie Storno-/Entwurfsrücksetzpfade noch offen; keine historische Änderung und keine native Aggregation. [Nachweis](THREE_WAY_NATIVE_POST_19.0.5.178.52.md).

### 12.12.2026 – 19.0.5.178.53: Explizite neue NTG aus ungeklärtem Altentwurf

Ausgang 178.52: beide GitHub-Workflows success; 830/833 Python-Tests (3 übersprungen), 332 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich. Separate native Aggregationsdiagnose weiterhin 7 statt 3. Neue NTG aus älterer, noch ungeklärter, nicht versendeter und nicht preisgebundener Entwurfszeile übernimmt den hinterlegten Zuschlagsfaktor in Vorschau und beim expliziten Speichern. Gelöschte/stornierte Entwürfe mit registriertem NTG-Preis belegen ihre Nummer weiterhin; neue NTG akzeptiert keine bereits vergebene Nummer. Elf isolierte Prüfungen des Kandidaten bestanden; sieben scheitern auf dem Ausgangscode (darunter auch isolierte Rechte-/Aufrufgrenzen, kein Beweis eines nativen Sicherheitsverstoßes). Drei native Regressionen ergänzt; neue CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung; gebundene Entwurfszeilen bleiben gesperrt. Keine native Bestellaggregation. [Nachweis](NTG_PENDING_VERSION_19.0.5.178.53.md).


### 12.12.2026 – 19.0.5.178.54: Lieferantenidentität vor nativer Freigabe/Versand

Ausgang 178.53: beide GitHub-Workflows success; 841/844 isolierte Python-Prüfungen, 335 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich. Separate Aggregationsdiagnose weiterhin 7 statt 3. Offene native SAB-P-Bestellungen mit Materialzuordnung prüfen unmittelbar vor Freigabe und offenem Versand/Druck den aktuellen Lieferantenkontakt, den gewählten gültigen Lieferantenartikel und genau eine passende Lieferantenartikelnummer im nativen Bestelltext. Elf isolierte Kandidatenprüfungen bestanden; zwei native Regressionen ergänzt. Keine automatische Korrektur historischer Belege; neue native CI, GUI/Odoo.sh und Stammdatenparalleltest offen. Keine native Aggregation. [Nachweis](NATIVE_PURCHASE_SOURCE_PREFLIGHT_19.0.5.178.54.md).


### 12.12.2026 – 19.0.5.178.55: explizite Lagerartikel im nativen Bestellentwurf

Neuer operativer Dialog für freie Lagerartikel mit tatsächlicher nativer Bestellung und Ledger-Spiegelung ausschließlich neuer gekennzeichneter direkter Zugänge/Retouren. 8 isolierte Kandidatenprüfungen erfolgreich, native End-to-End-Regression ergänzt; native CI und Odoo.sh/GUI noch offen. Keine vollständige Pflichtklassifizierung, keine Projektzusatz-/NTG- oder Aggregationsumsetzung. [Paketnachweis](NATIVE_FREE_STOCK_EXTRA_19.0.5.178.55.md).


### 12.12.2026 – 19.0.5.178.56: roten Lagerzusatz-Dialog korrigieren

Ausgang 178.55: Schnelltests success; Community 49019545565 rot (0 failures, 1 error von 338 Tests: Pflichtpreis beim Öffnen des neuen Lagerzusatzdialogs nicht gesetzt). Operative Korrektur der Wizard-Initialisierung und serverseitigen Preisübernahme bei Artikelwahl, bewusste Preiseingaben bleiben erhalten. Neun lokale isolierte Methodenausschnitt-Prüfungen erfolgreich, native End-to-End-Regression erweitert. Neue CI und Odoo.sh/GUI noch offen. Keine historische Änderung und keine vollständige Abnahme. [Nachweis](NATIVE_FREE_STOCK_WIZARD_PRICE_19.0.5.178.56.md).


### 12.12.2026 – 19.0.5.178.57: Materialverwendung vor Bestellfreigabe

Ausgang 178.56: Schnelltests 49024748441 und Community 49024748503 success; gelesene Logs: 866 Python-Tests (3 übersprungen), 338 native Odoo-Tests fehlerfrei, fünf PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich. Separate native Aggregationsdiagnose weiterhin 7 statt 3. Im tatsächlichen SAB-P-Materialeinkauf wird eine ungeklärte oder widersprüchliche Artikelverwendung in der Bestellzeile sichtbar und blockiert die vorhandene serverseitige Freigabeprüfung. Projektbedarf und ausdrücklich klassifizierter freier Lagerbestand sind unterscheidbar, reine Textzeilen ausgenommen. Unklassifizierte Entwurfszeilen bleiben korrigierbar; keine rückwirkende Einstufung. Sieben isolierte Kandidatenprüfungen erfolgreich, bestehende native Lagerzusatz-Regression erweitert. Neue CI und GUI/Odoo.sh noch offen. Projektzusatzdialog/NTG und vollständige Pflichtklassifizierung außerhalb des Materialeinkaufs noch offen. [Nachweis](MATERIAL_USAGE_PREFLIGHT_19.0.5.178.57.md).


### 12.12.2026 – 19.0.5.178.58: Interne Projektzusätze aus dem nativen Bestellentwurf

Neue explizite Materialverwendung im Dialog Artikel ergänzen; interne Mehrkosten erzeugen über die bestehende kontrollierte Materialrevision eine zugeordnete Einzel-/Gesamtstücklistenposition, Materialanforderung und native Bestellposition im vorhandenen Entwurf. Keine Änderung der Angebots-/Technikbasis, keine automatische Nachtrags- oder Vertragsänderung. 11 isolierte Prüfungen erfolgreich; neue native Regression und CI-/Odoo.sh-/GUI-Nachweis noch offen. NTG-Auswahl ausdrücklich gesperrt bis zur Nachtragsintegration, nur exakt offene Zusatzfehlmenge und bereits zugeordnete moderne Pakete. Keine vollständige Aggregation. [Nachweis](NATIVE_INTERNAL_PROJECT_EXTRA_19.0.5.178.58.md).


### 13.12.2026 – 19.0.5.178.59: technischer Nachtragsentwurf aus Zusatzbestellung

Ausgang 178.58: beide GitHub-Workflows success; 339 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben erfolgreich. Expliziter kundenabrechenbarer Projektzusatz erzeugt dieselbe zugeordnete Materialrevision und einen eindeutig verknüpften, gesperrten technischen Angebotsentwurf über die bestehende Kopierlogik. Original mit Revisionsverweis; exakte Kalkulationskomponentensuche im Entwurf. 11 isolierte Prüfungen der neuen Grenzfunktionen lokal erfolgreich; neue native Regression und CI-/Odoo.sh-/GUI-Nachweise offen. Keine kommerzielle Freigabe, keine Kalkulationsübernahme/Abrechnungsgrundlage, keine Aggregation. [Nachweis](NATIVE_PURCHASE_NTG_REVIEW_19.0.5.178.59.md).

### 13.12.2026 – 19.0.5.178.60: Kontrollierte Kalkulationsübernahme im technischen Nachtragsentwurf

Ausgang 178.59: beide GitHub-Workflows success; 340 native Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsfälle erfolgreich; separate Aggregation weiterhin 7 statt 3. Eindeutiger Normalmaterialtreffer kann im richtigen kopierten Verteiler explizit als NTG mit tatsächlichem Zusatz-EK, Komponentenverhältnis, bestehender Preis-/Zeit-/Nummerierungslogik und sicherer Materialherkunft übernommen werden. 9 isolierte lokale Prüfungen erfolgreich; erweiterte native Regression und neue CI/Odoo.sh/GUI noch offen. Keine komplexen/fehlenden Treffer, kein automatisches Wiederkalkulieren alter Entwürfe, keine kaufmännische Freigabe oder revisionsübergreifende Abrechnung. [Nachweis](NATIVE_PURCHASE_NTG_CALCULATION_19.0.5.178.60.md).

### 13.12.2026 – 19.0.5.178.62: Wirksame Einkaufs-NTG-Feldsperren

Ausgang 178.61: Schnelltests success; Community 49052879555 rot, 1 failure von 341 Tests. Spätere Schrankprodukt-View überschreibt NTG-readonly von Produkt/Menge; bestehende Schrankregel und NTG-Sperre kombiniert. LV/NTG-Picker, asynchroner Auswahlpfad und lesender RPC sind für verknüpfte Einkaufs-NTG gesperrt; native Regressionen und JS-Prüfungen erweitert. Fünf isolierte Python-Ausdruckstests und fünf JS-Assertions lokal bestanden. Neue CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine neue Abrechnungsfreigabe oder Aggregation. [Nachweis](NATIVE_PURCHASE_NTG_EFFECTIVE_LOCK_19.0.5.178.62.md).


### 13.12.2026 – 19.0.5.178.63: NTG-Schlussrechnungsschutz und nativer Abschlagsassistent

Ausgang 178.62: beide GitHub-Workflows success, 341 native Odoo-Tests und 5 PostgreSQL-Tests erfolgreich, beide Mindestbestandsproben PASS, native Aggregationsdiagnose weiter 7 statt 3. Technische Entwürfe werden auch am nativen Abschlagsassistenten gesperrt; im Original sichtbarer Hinweis und tatsächlicher _post-Schutz bei Abschluss sämtlicher positiver Vertragsmengen mit ungeklärtem Einkaufs-NTG. Echte Teilentwürfe weiterhin möglich, keine zusätzliche Abschlags-/Gutschriftensperre durch die Mengenprüfung. 10 lokale isolierte Prüfungen bestanden; native Kandidaten-CI, Betrags-/Abschlagsworkflow, Parallel-/Rollen-/GUI-Nachweis und verbindliche Revisionsabrechnung offen. [Nachweis](NATIVE_PURCHASE_NTG_BILLING_GUARD_19.0.5.178.63.md).


### 13.12.2026 – 19.0.5.178.64: Native NTG-Abrechnungsregression mit Buchhaltungsfixture

Ausgang 178.63: Schnelltests success; Community 49064176488 rot (0 failures, 1 error von 342 Tests), fehlendes Verkaufsjournal im aktiven Testunternehmen. Native synthetische Journal-/Kontenfixture ergänzt, Regression zusätzlich auf gemeinsame Buchung zweier Entwürfe 4+6, anschließende zulässige Teilrechnung und gesperrte Schlussrechnung erweitert. Syntax der neuen Testmethode lokal geprüft; native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine Änderung der Laufzeit-/Buchungslogik, keine neue kaufmännische Freigabe oder Aggregation. [Nachweis](NATIVE_PURCHASE_NTG_BILLING_FIXTURE_19.0.5.178.64.md).


### 13.12.2026 – 19.0.5.178.65: Dokumentierte Entscheidung zur Nichtabrechnung technischer Einkaufs-NTG

Ausgang 178.64: beide GitHub-Workflows success; 342 native Tests, fünf PostgreSQL-Paralleltests und beide Mindestbestandsproben erfolgreich. Separate Aggregationsdiagnose weiterhin 7 statt 3. Vertriebsleitung kann einen konkret zugeordneten Nachtrag mit Begründung ausdrücklich nicht zur Abrechnung vorsehen. Festgeschriebener Materialstand, Bearbeiter und Datum; der ursprüngliche Auftrag bleibt unverändert. Eine unveränderte Entscheidung ist idempotent, ein späterer Zusatzbedarf bleibt separat ungeklärt. Zehn isolierte Kandidatenprüfungen erfolgreich, native E2E-Regression erweitert. Neue CI/Odoo.sh/GUI noch offen; keine genehmigte Revisionsabrechnung, keine historische oder produktive Änderung. [Nachweis](NATIVE_PURCHASE_NTG_NO_BILL_19.0.5.178.65.md).

### 13.12.2026 – 19.0.5.178.66: Manuelle Nachtragskalkulation ohne eindeutigen Stammdatentreffer

Ausgang 178.65: beide GitHub-Workflows success (49074102204 / 49074102220); gelesenes Joblog 150954061866: 342 native Odoo-Tests ohne Fehler, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS, separate Aggregationsdiagnose weiterhin KNOWN_FAIL 7 statt 3. Neuer manueller Dialog im zugeordneten technischen Einkaufs-NTG für einen eindeutigen einzelnen Materialartikel: tatsächliche Menge und EK, ausdrücklich festgelegte Gesamtarbeitszeit je Einheit, neuer Kalkulationsartikel nur bei Bestätigung, Übernahme über bestehende NTG-Preis-/Nummerierungslogik. Sieben isolierte Kandidatenprüfungen erfolgreich, native End-to-End-Regression ergänzt; native CI, Odoo.sh und GUI noch separat nachweisen. Keine kaufmännische Genehmigung oder Abrechnung, keine Änderung historischer Buchungen. [Nachweis](NATIVE_PURCHASE_NTG_MANUAL_19.0.5.178.66.md).


### 13.12.2026 – 19.0.5.178.67: Projektwerte ohne doppelte technische Nachtragsentwürfe

Ausgang 178.66: beide GitHub-Workflows success (49078609722 / 49078609666); ausgelesenes Community-Joblog 150968282133: 343 native Tests ohne Fehler, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS, separate Aggregationsdiagnose weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Technische Einkaufs-NTG-Entwürfe sind Kopien mit zusätzlicher Kalkulation, keine beauftragten Leistungen. Die vorhandene operative Projekt-Angebotssumme und Stundenberechnung schließt diese Entwürfe nun aus; normale Angebote und Aufträge bleiben unverändert in der Summe. Projekt-Angebotsliste zeigt Entwurfskennzeichnung, Ursprung und offenen Nachtragsstatus. Upgrade-Skript aktualisiert ausschließlich die beiden abgeleiteten Projektkennzahlen betroffener Projekte, keine Angebots-, Rechnungs-, Bestell- oder Lagerhistorie. Sieben isolierte Kandidatenprüfungen an exakt rekonstruiertem Methodenkörper und View-Fragment bestanden; sechs scheitern mit unverändertem Ausgangsmethodenkörper. Native E2E-Regression erweitert. Kandidaten-CI, Upgrade-/GUI-/Rollenabnahme, kaufmännische Genehmigung und verbindliche Revisionsabrechnung offen. [Nachweis](NATIVE_PURCHASE_NTG_PROJECT_TOTALS_19.0.5.178.67.md).


### 13.12.2026 – 19.0.5.178.68: Kundenbeauftragung des zusätzlichen NTG dokumentieren

Ausgang 178.67: beide GitHub-Workflows success (49084429621 / 49084429615); ausgelesenes Community-Joblog 150986510390: 343 native Tests ohne Fehler, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS, separate Aggregationsdiagnose weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Isoliert 935 von 938 Python-Tests erfolgreich, 3 übersprungen. Neuer kaufmännischer Entscheidungsweg am technischen Entwurf: explizite Referenz der Kundenbeauftragung, Prüfung der vollständigen eindeutigen NTG-Material-/Kalkulationszuordnung, festgeschriebener zusätzlicher Netto-VK mit Herkunft, Datum und Bearbeiter; keine kopierten Altpositionen. Neue Zusatzmaterialien öffnen einen separaten Entwurf. Die dokumentierte Beauftragung ist ausdrücklich noch keine aktivierte revisionsübergreifende Rechnungsstellung; bestehende Abrechnungssperren bleiben erhalten. Neun lokale isolierte Tests des neuen Snapshot-Helfers und Python-Syntax der neuen Dateien erfolgreich; native E2E-Regression ergänzt. Keine historischen Änderungen. GitHub-Kandidaten-CI, Odoo.sh, parallele Freigabetests und GUI-Abnahme offen. [Nachweis](NATIVE_PURCHASE_NTG_CUSTOMER_EVIDENCE_19.0.5.178.68.md).


### 13.12.2026 – 19.0.5.178.69: Nachtrags- und Abrechnungsübersicht am Ursprungsauftrag

Ausgang 178.68: beide GitHub-Workflows success; gelesenes Community-Joblog 151002149861: 343 native Odoo-Tests, fünf PostgreSQL-Paralleltests und beide Mindestbestandsproben erfolgreich. Separate Aggregationsdiagnose weiterhin 7 statt 3. Neue operative lesende Übersicht in Technische Nachträge: dokumentierte Zusatzwerte ohne kopierte Altpositionen, Material-/Kalkulationsabweichung, offene Nachträge, eindeutig verknüpfte sichtbare gebuchte Netto-Rechnungszeilen inkl. Gutschriften/Abschlagsverrechnung. Keine Aktivierung der Abrechnung; keine Änderung historischer Belege. 12 isolierte Helper-Prüfungen erfolgreich, bestehende native E2E-Regressionen erweitert, neue CI/Odoo.sh/GUI noch offen. [Nachweis](docs/NATIVE_PURCHASE_NTG_OVERVIEW_19.0.5.178.69.md).


### 13.12.2026 – 19.0.5.178.70: Dokumentierter NTG mit aktuellem Einkaufsbedarf abgleichen

Ausgang 178.69: 343 native Tests ohne Fehler, 956/959 Python (3 übersprungen), fünf PostgreSQL-Paralleltests und beide Mindestbestandsproben erfolgreich. Separate Aggregation weiterhin 7 statt 3. Gemeinsamer Bedarfsabgleich vor kaufmännischer Entscheidung, im aktuellen Nachtragsstatus und bei Wiederholung; Abweichung zeigt Warnung, schließt Wert aus der aktuellen Summe aus und verhindert scheinbar erfolgreiche Wiederholungsentscheidung. Sieben isolierte Kandidatenprüfungen erfolgreich, native Regression ergänzt; neue CI, Odoo.sh/GUI noch offen. Keine Aktivierung der revisionsübergreifenden Abrechnung. [Nachweis](NATIVE_PURCHASE_NTG_REQUIREMENT_ALIGNMENT_19.0.5.178.70.md).


### 13.12.2026 – 19.0.5.178.71: Technische Sammelbearbeitung aus der Artikelmatrix

Ausgang 178.70 (aab61cb386ba2badc7641ff1442fde23ae397f38): beide GitHub-Workflows success (49106275328 / 49106275406); gelesene Logs: 964 von 967 Python-Prüfungen (3 übersprungen), 343 native Odoo-Tests, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsprüfungen erfolgreich. Separate native Aggregation unverändert 7 statt 3 (Fehler). Operativer Matrix-Link öffnet alle aktuell bearbeitbaren technischen Zuordnungen desselben Artikels in mindestens zwei Verteilern; native Mehrfachauswahl für Menge je Zuordnung, EK und Bemerkung, bestehender Einzelpositionseditor für Identitätsänderungen. Kein automatischer Sammelaustausch, keine Änderung historischer Belege. Sechs lokale isolierte Selektor-/Render-Prüfungen und vier JS-Selektorprüfungen erfolgreich; neue CI/GUI offen. [Nachweis](NATIVE_MATRIX_TECHNICAL_BULK_19.0.5.178.71.md).

### 13.12.2026 – 19.0.5.178.72: Deterministische technische Matrix-Auswahl

Ausgang 178.71 (ae2fcd576cec7a717999c7f880450f6d3ce283c8): Schnelltests 49111586946 erfolgreich (965/968 Python, 3 übersprungen; 75 JS); native Integration 49111586937 fehlgeschlagen (gelesener Job 151072374039: 1 failed, 0 error(s) of 344 tests). Der neue Matrix-Test verglich dieselbe ID-Menge in unterschiedlicher Reihenfolge. Gemeinsamer Action-Builder liefert nun sortierte IDs ohne Änderung der Auswahlmenge oder Rechte. Native Regression prüft die tatsächliche Domain und umgekehrte Reihenfolge; Mengen-/EK-/Audit-/Baseline-Prüfungen unverändert. Fünf isolierte Methodenkörperprüfungen erfolgreich (zuvor sechs fehlerhafte Assertions/Subtests). Neue CI und Odoo.sh/GUI noch offen; keine Änderungen an Buchungen oder Produktivdaten. [Nachweis](NATIVE_MATRIX_TECHNICAL_SCOPE_19.0.5.178.72.md).


### 13.12.2026 – 19.0.5.178.74: Technische Sammelentfernung und EK-Vorschau

Ausgang 178.73 (dce65ac9a9444b5c4dd7bf502c336639d4b7f4fa): Schnelltests 49124440764 und Community 49124440778 success. Gelesene Logs: 975/978 Python (3 übersprungen), 75 JS, 345 native Odoo-Tests, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben. Separate native Aggregation unverändert 7 statt 3. Technische Sammelentfernung ausgewählter, noch bearbeitbarer Zuordnungen mit ausdrücklicher Bestätigung, Pflichtgrund, aktueller Ausgangsauswahl, normalen Löschrechten und bestehendem Audit je Verteiler. Gemeinsame EK-Vorschau für Austausch/Entfernung zeigt ausgewählte Mengen und vorher/nachher/Differenz, unbekannte Preise ausdrücklich statt Nullpreisannahme. Zwölf lokale isolierte Prüfungen des neuen Methodenkörpers erfolgreich; neue native Regression ergänzt, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung. [Nachweis](NATIVE_MATRIX_TECHNICAL_REMOVE_19.0.5.178.74.md).


### 13.12.2026 – 19.0.5.178.75: Einkaufs-Matrixzelle direkt und verbindlich je Verteiler bearbeiten

Ausgang 178.74 (4770bd31b6d78dc42835eb1e7216d78ffeecbb4f): Schnelltests 49130705535 und Community 49130705601 success; 987/990 Python, 75 JS, 346 native Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsproben. Native Aggregation weiterhin 7 statt 3. Neue direkte Einkaufs-Zellaktion öffnet bestehenden Änderungsdialog mit unveränderlichem Verteilerumfang, vollständigem Paket-Fingerprint und Kostenvergleich; kein zusätzlicher technischer Freigabeschritt. Native Regressionen erweitert, neue CI und GUI/Odoo.sh noch offen. [Nachweis](NATIVE_MATRIX_PURCHASE_CABINET_19.0.5.178.75.md).


### 13.12.2026 – 19.0.5.178.76: unbekannte EK in der Einkaufs-Matrixbearbeitung

Operative Korrektur der Schrank-/Positions-/Projektvorschau: fehlender EK bei positiver aktiver Menge wird nicht als Einsparung angezeigt; bekannte Teilbeträge bleiben sichtbar, davon abhängige Deltas sind nicht erfasst. Kompakte Beträge und Deltas im Einkaufsdialog bei unvollständigen Preisen ausgeblendet. Keine Änderung der Buchungslogik, historischen Referenzen oder Freigaben. Sechs lokale isolierte Prüfungen bestanden, neue native Regression ergänzt. Native Kandidaten- und GUI-Abnahme offen. Ausgang 178.75: native Community-Integration erfolgreich; gesonderte Aggregationsprobe weiterhin 7 statt 3. Details: [Paketnachweis](NATIVE_MATRIX_PURCHASE_UNKNOWN_EK_19.0.5.178.76.md).


### 13.12.2026 – 19.0.5.178.77: unabhängiger Wareneingangsabgleich auch bei gleicher Einheit

Ausgang 178.76 (`9eadb653c229a0b03e101a3fbaf4ff1969a70a2e`): GitHub-Schnelltests 49143155984 und Community 49143155976 success; 994/997 isolierte Python-Prüfungen (3 übersprungen), 347 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Die operative direkte Liefermengenerfassung prüft bei identischer Bestell- und Lagereinheit jetzt ebenfalls die tatsächlich abgeschlossenen zählenden Lagerbewegungen statt die gerundete Empfangsanzeige mit sich selbst abzugleichen. Falsche Artikel und nicht endliche/negative Bewegungsmengen werden abgewiesen. Neun lokale isolierte Methodenkörperprüfungen erfolgreich (Ausgang: neun fehlgeschlagene Assertions/Subtests). Native Regression mit echter Teil-/Restbuchung und Fehler-Injektion in den lesenden Bewegungsresolver erweitert; Kandidaten-CI, Odoo.sh und GUI offen. Keine historische oder produktive Datenänderung; keine operative Bestellaggregation. [Nachweis](NATIVE_RECEIPT_EXACT_HISTORY_19.0.5.178.77.md).


### 13.12.2026 – 19.0.5.178.81: Keine stille Lagerhistorienkorrektur bei Modulupgrade

Ausgang 178.80 (2c62d29fb69edf7dc04d71f7feffb5c179b1cd0a): Schnelltests 49168696404 und Community 49168697092 success; gelesene Logs 1025/1028 Python (3 übersprungen), 349 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Aggregation weiterhin 7 statt 3. Der tatsächlich vorhandene stock.move.init-Hook schrieb bei Registry-Initialisierung fehlende Zuordnungen aus dem heutigen Bestellbedarf ohne Status-/Firmengrenze nach. Dieser automatische Schreibpfad entfällt. Neue Bewegungen behalten ihre vorhandenen Vorbereitungs-/Split-Hooks; unklare Altdaten werden nicht automatisch repariert. Zwei isolierte lokale Methodenausschnitt-Prüfungen (Ausgangs-SQL und Kandidat ohne SQL) erfolgreich; echte synthetische Odoo-Regression für abgeschlossene und offene Restbewegung ergänzt, Kandidaten-CI noch offen. Keine historische oder produktive Datenänderung durch diesen Lauf. Siehe [Nachweis](docs/STOCK_MOVE_UPGRADE_HISTORY_GUARD_19.0.5.178.81.md).


### 14.12.2026 – 19.0.5.178.82: Lieferantenretoure an nachgewiesenen Wareneingang binden

Ausgang 178.81 (12a270a28aa589a1a4faa6f36b7dc87cbd55e063): Schnelltests 49174286511 und Community 49174286499 success; Logs 1026/1029 Python (3 übersprungen), 350 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Der native Retourenassistent leitete eine fehlende historische Materialzuordnung aus dem heutigen Bestellpositionslink ab; der native Buchungseinstieg prüfte die vier Zuordnungsfelder nicht vollständig. Beide operativen Pfade prüfen jetzt die belegte direkte Herkunft und sperren widersprüchliche Zuordnungen. 12 isolierte Prüfungen bestanden; zwei Verhaltensregressionen scheitern auf dem Ausgangscode. Bestehende native Retouren-/Restlieferungsregression mit synthetischer Fehler-Injektion erweitert. Kandidaten-CI und Odoo.sh/GUI noch offen; keine historische oder produktive Datenänderung, keine native Aggregation. [Nachweis](NATIVE_SUPPLIER_RETURN_ORIGIN_19.0.5.178.82.md).

### 14.12.2026 – 19.0.5.178.83: Projektmaterial über mehrere Kundenaufträge

Ausgang 178.82 (e51bcb16a718e2dc93ac0e3e565a1c4fd6e8a50c): Schnelltests 49181166790 und Community 49181166827 success; gelesene Logs: 1038/1041 isolierte Python-Prüfungen (3 übersprungen), 350 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsdiagnose weiterhin 7 statt 3. Die bestehende projektweite Bevorzugung moderner Beschaffungspakete blendete Gesamtstücklistenbedarf anderer Kundenaufträge desselben Projekts aus. Auswahl nun je Kundenauftrag; aktuelle Projektkennzahlen und Material-Drilldown benutzen denselben Selektor. Keine Doppelzählung der Gesamtstückliste desselben Auftrags, keine stornierten/optionalen Positionen. Fünf isolierte Methodenkörperprüfungen erfolgreich (zwei scheitern auf dem Ausgangscode); native synthetische Regression ergänzt und deren Syntax lokal geprüft. Kandidaten-CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung; keine native Bestellaggregation. [Nachweis](PROJECT_PROCUREMENT_ORDER_SCOPE_19.0.5.178.83.md).

### 14.12.2026 – 19.0.5.178.84: Physische Materialvollständigkeit bei fehlendem EK

Ausgang 178.83 (`b34f7c3e07313f95beb42c45066f44ce440c781e`): Schnelltests 49188170722 und Community 49188170766 success, 1046 isolierte Python-Tests (3 übersprungen), 351 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Bestellaggregationsprobe weiterhin 7 statt 3. Gemeinsame operative Projekt-/Paket-/Stücklistenregel verhindert 100 % trotz fehlenden Null-EK-Artikels und vermeidet eine falsche Vollständigkeit bei gerundet 100 %. Zwölf lokale isolierte Tests erfolgreich (neun Rechentests, drei Projekt-Methodentests; zwei Fehler auf dem Ausgangscode reproduziert); native Regression ergänzt, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung; keine native Aggregation. [Nachweis](PROCUREMENT_PHYSICAL_PROGRESS_19.0.5.178.84.md).

### 14.12.2026 – 19.0.5.178.85: Einheitensicherheit bei nativer Bestellerzeugung und Freigabe

Ausgang 178.84 (`5aeac3ad3e9a471a3cd9df225326580d74431758`): Schnelltests 49195032692 und Community 49195032601 success, gelesene Logs 1058 Python (3 übersprungen), 352 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Gesamte Bedarfsauswahl vor Produkt-UoM-Synchronisation geprüft, anschließende vollständige Kontrolle im Savepoint; keine automatische Änderung einer Referenzeinheit bei vorhandenen Bestellpositionen oder Lagerbewegungen einer Variante. Freigabe und Versand prüfen aktuelle Lieferanten-/Bedarfseinheit. 21 isolierte lokale Tests erfolgreich; zwei alte Fehlverhalten reproduziert, zwei native Regressionen ergänzt. Kandidaten-CI, Odoo.sh und GUI offen. Keine historische oder produktive Datenänderung und keine operative Aggregation. [Nachweis](NATIVE_PURCHASE_UOM_SELECTION_19.0.5.178.85.md).


### 14.12.2026 – 19.0.5.178.86: Native Historie unterhalb des Formulars

Ausgang 178.85 (`280d7acc42c846c229fb5a323b5f1a525cf666e9`): Schnelltests 49202048501 und Community 49202048512 success; gelesene Logs 1068 Python (3 übersprungen), 354 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Der bisher vollständig ausgeblendete native Nachrichtenbereich erhält einen standardmäßig geschlossenen, aufklappbaren Abschnitt unter dem Formular. Vier lokale isolierte Prüfungen einschließlich drei Chromium-Methoden bestanden (nachgebauter nativer Compiler-DOM, keine echte OWL/Odoo-Session). Native Asset-/GUI-/Rollenabnahme noch offen. Keine historische oder produktive Datenänderung; keine Bestellaggregation. [Nachweis](NATIVE_FORM_HISTORY_19.0.5.178.86.md).


### 14.12.2026 – 19.0.5.178.87: Kompatible freie Lagerzusätze im nativen Bestellentwurf bündeln

Ausgang 178.86 (`487b7900c995f43ed3a1ff062dc7bebb28d7c0d5`): Schnelltests 49208253764 und Community 49208253745 success; gelesene Logs 1072 Python (6 übersprungen), 354 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3. Tatsächlicher Zusatzartikelwizard bündelt ausschließlich neue, kompatible freie Lagerpositionen in genau einer bestehenden nativen Entwurfszeile. Gleicher Artikel, Lieferantenartikel, UoM, Preis, Rabatt, Text, Steuer-/Geschäftskonditionen und Lieferkalendertag; vorhandener genauer Termin und Beträge bleiben erhalten. Keine Aggregation von Projektmaterial, historischen, bereits gebuchten oder mehrdeutigen Positionen. Sechs isolierte lokale Regressionen erfolgreich; native Bestell-/Wareneingangs-/Retourenregression erweitert, Kandidaten-CI und Odoo.sh/GUI noch offen. [Nachweis](NATIVE_FREE_STOCK_AGGREGATION_19.0.5.178.87.md).


### 14.12.2026 – 19.0.5.178.88: Eindeutige Rechnungspositionsherkunft bei offenen NTG

Ausgang 178.87 (`d971a9be0080b27f9f114b1a9d8018052090fb0c`): Schnelltests 49215318187 und Community 49215318213 success; gelesene Logs 1078 Python (6 übersprungen), 354 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3. Der native NTG-Buchungsschutz weist mehrdeutige mengenbezogene Rechnungs-/Gutschriftenlinks ab und prüft sämtliche positiven Vertragspositionen statt früh beim ersten Teilrest abzubrechen. 13 lokale isolierte Methodenkörperprüfungen erfolgreich (vier scheitern auf dem Ausgangscode); native Regression erweitert. Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung und noch keine revisionsübergreifende Fakturierung. [Nachweis](PURCHASE_NTG_INVOICE_LINE_IDENTITY_19.0.5.178.88.md).


### 14.12.2026 – 19.0.5.178.89: Mengen- und Herkunftsprüfung bei offener NTG-Abrechnung

Ausgang 178.88 (`38f8201a79d2899b064893376587086293b1a551`): Schnelltests 49223129917 und Community 49223129985 success; gelesene Logs 1083 Python (6 übersprungen), 354 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben ohne Fehler. Separate Projektaggregationsprobe weiterhin 7 statt 3. Der vorhandene native Rechnungsbuchungsschutz prüft bei offenen technischen Nachträgen zusätzlich die eindeutige Artikel-, Firmen- und Währungsidentität, nichtnegative endliche Rechnungs-/Umrechnungsmengen und die Vermeidung neuer Übermengen je positiver Vertragsposition, auch wenn weitere Positionen offen sind. 14 lokal isolierte Prüfungen der geänderten Methodenkörper bestanden (Ausgang sieben Fehlschläge und ein Fehler). Native Mehrpositionsregression erweitert; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung und noch keine revisionsübergreifende Fakturierung. [Nachweis](PURCHASE_NTG_INVOICE_QUANTITY_SCOPE_19.0.5.178.89.md).

### 14.12.2026 – 19.0.5.178.90: Artikel-EK je Verteiler in beiden operativen Materialmatrizen und im Excel-Export

Ausgang 178.89 (6f80292193d2f63da0320476b97b3e748978f952): Schnelltests 49230550009 und Community 49230549985 success; gelesene Logs: 1089 isolierte Python-Prüfungen (6 übersprungen), 354 native Tests, 5 PostgreSQL-Paralleltests, 2 Mindestbestandsproben ohne Fehler. Separate native Aggregationsdiagnose bleibt 7 statt 3 (Job 151453223239). Die neue Detailtabelle zeigt Original-, Technik- und aktuelle Menge sowie Netto-EK und beide Abweichungen je Artikel/Verteiler. Historische Artikel bleiben bei Austausch sichtbar, optionale/unzugeordnete Mengen getrennt, unbekannte Preise oder Referenzen als Nicht erfasst. Verwendet dieselben bereits zugriffsgeprüften Daten, keine Datenänderung. Acht isolierte Kandidatenprüfungen einschließlich echtem XLSX-Roundtrip bestanden (lokal Originalexport und extrahierte unveränderte Matrix-/Preisfunktionen); zwei bestehende native Regressionen erweitert, Kandidaten-CI und GUI/Odoo.sh noch offen. [Nachweis](MATERIAL_MATRIX_ARTICLE_CABINET_COSTS_19.0.5.178.90.md).


## 14.12.2026 – 19.0.5.178.92: Materialmatrix mit beiden prozentualen EK-Abweichungen

Ausgang 229b30b7ec9bb88d6876985abcb6f79ea8df9b7d (178.91). Community 49247221452: 360 native Tests ohne Fehler, einschließlich der korrigierten Angebotsregisterfolge; 5 PostgreSQL-Prüfungen und 2 Mindestbestandsproben PASS. Schnelltests 49247221459: 1098 Python-Prüfungen, 6 übersprungen; JavaScript erfolgreich. Separate native Projektaggregationsprobe weiterhin 7 statt 3 (Job 151508040598). Die operative Matrix in Auftrag und Beschaffungspaket zeigt zusätzlich zu den unveränderten EUR-Deltas beide Prozentabweichungen je Artikel, Verteiler und Gesamtumfang; Detail je Artikel/Verteiler ebenfalls. Nullbasis ohne Prozent, unbekannte Preise bleiben unbekannt. Excel exportiert Prozentwerte numerisch mit eigener Formatierung, nicht als Text oder Formel; Mengen- und EUR-Spalten bleiben erhalten. Nur Präsentation, keine Datenmutation oder neue Freigabelogik. Regressionen ergänzt; Kandidaten-CI und Odoo.sh/GUI noch offen. [Paketnachweis](MATERIAL_MATRIX_PERCENT_19.0.5.178.92.md).


### 14.12.2026 – 19.0.5.178.93: verifizierte Bestellbezüge in der Materialmatrix

Ausgang 178.92: beide GitHub-Workflows success; 360 native Tests ohne Fehler, 1101 isolierte Python-Prüfungen (6 übersprungen), 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3. Beide Live-Matrizen weisen inkonsistente aktive Bestellbezüge (fremder Bedarf/Artikel, Textzeile, unvereinbare Einheit) ausdrücklich als unvollständig aus; falsche Null-Fehlmengen werden nicht bestätigt, gültige übrige Bezüge bleiben erhalten. Sieben lokale isolierte Prüfungen erfolgreich (vier Fehlschläge auf Ausgang); native Regression erweitert, Kandidaten-CI und Odoo.sh/GUI offen. Keine historische oder produktive Datenänderung. [Nachweis](MATRIX_NATIVE_LINK_INTEGRITY_19.0.5.178.93.md).


### 14.12.2026 – 19.0.5.178.94: Projektbeschaffung mit überprüften Bestellbezügen und Bedarfseinheiten

Ausgang 178.93 (`579f0dbd2ce87d69088921fc2879192ec8fe32b7`): Schnelltests 49269379543 success (1108 Python-Prüfungen, 6 übersprungen; JavaScript success), Community 49269379571 success (360 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS); separate Aggregationsprobe weiterhin 7 statt 3 (Job 151583381539). Projektübersicht und Projektmaterialliste zählen inkonsistente aktive Bestellbezüge nicht mehr als gesicherte Beschaffung; sichtbarer Prüfhinweis, Bestellt/Geliefert in Bedarfseinheiten statt roher Bestelleinheit. Bei storniertem nativem Bezug bleibt ein vorhandener gültiger Altbezug maßgeblich. Zehn lokal isolierte Prüfungen der neuen Methodenkörper mit Doppeln bestanden; native synthetische Regression ergänzt. Keine historische oder produktive Datenmutation. Kandidaten-CI, Odoo.sh/GUI noch offen. Keine operative Projektaggregation. [Nachweis](PROJECT_NATIVE_PROGRESS_INTEGRITY_19.0.5.178.94.md).


### 14.12.2026 – 19.0.5.178.95: Lagerzusätze beim Zusammenführen offener Bestellvorschläge

Ausgang 178.94 (`414fda7642553ce1b16fb276630b97b5743fda0c`): Schnelltests 49279853103 success (1118 Python-Prüfungen, 6 übersprungen; JavaScript success), Community 49279853107 success (361 native Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS). Separate Projektaggregationsprobe weiterhin 7 statt 3 (Job 151619535660). Die bestehende Lieferanten-Sammelaktion scheiterte laut Quellcode bei Lagerzusätzen an der Artikelidentitätssperre. Sie verschiebt diese nun ausschließlich serverseitig unter den vorhandenen Bestellkopfsperren zwischen kompatiblen, unversendeten Entwürfen; identische Lagerzeilen mit exakt gleichem Lieferzeitpunkt werden bei unveränderten Konditionen und Beträgen zusammengeführt. Abweichende Zeilen bleiben getrennt. Neun isolierte Kandidatenprüfungen erfolgreich, native Bestell-/Wareneingangs-/Retourenregression erweitert, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenmutation; keine operative Mehrfachzuordnung von Projektbedarfen. [Nachweis](NATIVE_FREE_STOCK_DRAFT_MERGE_19.0.5.178.95.md).


### 14.12.2026 – 19.0.5.178.96: konsistente Lieferantenkandidaten im Bestell- und Zuordnungsdialog

Ausgang 178.95 (`573ee40ac7b7086bc816f73d9905b4af4fcfe3cd`): beide CI-Läufe success; Community-Log 361 native Tests ohne Fehler, beide Mindestbestandsproben PASS, separate Projektaggregation weiterhin 7 statt 3. Native Bestellauswahl, Zuordnung und Kostenprüfung nutzen denselben Kandidatenfilter; inaktive/fremde Lieferantenkontakte, unbrauchbare Artikelnummern und falsche Referenzeinheiten werden nicht mehr als verfügbare Lieferanten gewertet. Acht isolierte lokale Prüfungen erfolgreich, zwei native Regressionen ergänzt. Kandidaten-CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine operative Projektaggregation. [Nachweis](SUPPLIER_SELECTION_ELIGIBILITY_19.0.5.178.96.md).


### 14.12.2026 – 19.0.5.178.97: native Wareneingangsbuchung ohne automatische Eingangsrechnung

Ausgang 178.96 (afcba4c9c103e0ec4a10d4e12f49955c00ab0771): beide GitHub-Workflows success; 1135 isolierte Python-Prüfungen (6 übersprungen), 363 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3. Neue serverseitige aufruflokale Sperre gegen Rechnungs-/Gutschriftenerzeugung während nativer SAB-P-Lieferanteneingänge (button_validate und _action_done), einschließlich direkter ORM-Anlage und Bestellaktion, ohne Bestandsbewertungsbuchungen oder separate Rechnungsaktionen zu sperren. Acht isolierte Kandidatenprüfungen erfolgreich, eine native Regression ergänzt; neue CI, Enterprise-Bewertungs-/GUI-Abnahme offen. Keine historische oder produktive Datenänderung, keine operative Projektaggregation. [Nachweis](NATIVE_RECEIPT_BILL_BOUNDARY_19.0.5.178.97.md).


### 14.12.2026 – 19.0.5.178.98: tatsächliche Liefermenge statt gerundetem Verpackungsstatus

Ausgang 178.97 (`40a846499f3a3b1176e16004631b24fa21bca9e2`): beide CI-Läufe success (49315207502 / 49315207430); 1143 isolierte Python-Prüfungen, davon 6 übersprungen; 364 native Odoo-Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3 (Job 151743222211). Die beiden operativen nativen Buchungsgrenzen und die Materialstatusanzeige nutzen nun dieselbe verifizierte, ungerundete Umrechnung abgeschlossener Bewegungen in die Bedarfseinheit. Ein gerundeter voller Pack darf einen tatsächlichen Restbedarf nicht als geliefert markieren. Ungültige Zuordnungen bestätigen keinen Lieferfortschritt; keine historische Reparatur. Zehn lokale isolierte Kandidatenprüfungen erfolgreich (Modelldoppel, keine Odoo-Laufzeit), eine native Regression mit 250er Pack, 249/1 Stück und Retoure ergänzt; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine operative Projektaggregation. [Nachweis](NATIVE_RECEIPT_EXACT_STATUS_19.0.5.178.98.md).


### 14.12.2026 – unabhängiger E2E-Abnahmenachweis Bestellaggregation (Modul 19.0.5.178.98 unverändert)

Ausgang `39724cb0dac0b9cfeba27393c33d86aebb274952`: Schnelltests und reguläre Community-Integration success (365 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsprüfungen); separate Aggregationsprobe weiterhin 7 statt 3. Die bestehende synthetische Aggregationsprobe fordert jetzt vor der abschließenden Zeilenzahlprüfung auch die tatsächliche Teil-/Restlieferung, bedarfsgerechte Retoure, Wiederherstellung, Ersatzlieferung und separate Eingangsrechnung mit exakten Bestell-, Projekt- und Lagermengen. Sieben isolierte Logprüfertests bestanden; Syntax des neuen Methodenausschnitts geprüft. Kein operativer Modellumbau, keine historische oder produktive Änderung. Native Kandidaten-CI und Odoo.sh/GUI noch offen. [Nachweis](NATIVE_AGGREGATION_E2E_GATE_2026-12-14.md).


### 14.12.2026 – 19.0.5.178.99: native Entwurfszusammenführung ohne unbeabsichtigte Neuberechnung

Ausgang `c35ae727770a969c875bd8c6f31a5b6501d76a6e`: Schnelltests success, Community failure (49340234285, Job 151833164291; 0 failed, 1 error of 365). Freie Lagerzeile scheitert an Konditionsvergleich beim Wechsel des Bestellkopfs. Kandidat nutzt die native Odoo-19-Berechnungsgrenze nur für die private Relokation; vollständiger Vergleich und Rollback bleiben erhalten. 12 isolierte Relokationsprüfungen plus 4 gezielte Modelldoppelprüfungen bestanden; nativen End-to-End-Test präzisiert, Kandidaten-CI und Odoo.sh/GUI offen. Keine historische oder produktive Änderung, keine operative Projektaggregation. [Nachweis](NATIVE_FREE_STOCK_RELOCATION_RECOMPUTE_19.0.5.178.99.md).


### 14.12.2026 – 19.0.5.178.100: NTG-Nichtabrechnung und Rechnungsassistent

Ausgang `671ffe7e15590b1c91c484f49f6d0c8d160367fb`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS). Separate native Aggregationsprobe erreicht den E2E-Lager-/Rechnungsweg, scheitert weiter mit 7 statt 3. Abweichende bzw. nur einseitig entfernte physische NTG-Einzelstücklistenzeilen halten die kaufmännische Klärung offen; bestehende Entscheidungen bleiben nur bei übereinstimmendem Umfang wirksam. Nativer Rechnungsassistent warnt vor technischen Entwürfen bzw. offener Nachtragsabrechnung, zulässige Teil-/Abschlagsentwürfe unverändert. Neun lokale isolierte Kandidatenprüfungen erfolgreich, zwei native Methoden erweitert; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine operative Projektaggregation oder vollständige revisionsübergreifende Abrechnung. [Nachweis](NATIVE_PURCHASE_NTG_SCOPE_WARNING_19.0.5.178.100.md).


### 14.12.2026 – 19.0.5.178.101: Rechnungsassistent mit expliziter Vertriebssicht

Ausgang `659f08331835fc247a64e5c6b3df8cb1617b8948`: Schnelltests 49366402691 success, Community 49366402678 failure (Job 151927141203, 0 failed, 1 error of 365). Tatsächlicher Fehler: AccountTestInvoicingCommon-Benutzer hat keine native Create-ACL für sale.advance.payment.inv; neue Warnungsregression brach vor fachlicher Prüfung ab. Odoo-19-Quellcode bestätigt Wizard-ACL für sales_team.group_sale_salesman und nativen Footer create_invoices. Neuer synthetischer Vertriebsbenutzer für die Wizardprüfung, unveränderte Buchungsrolle; keine ACL-Erweiterung. In technischen NTG-Entwürfen wird der native Erstellungsbutton zusätzlich zur bestehenden serverseitigen Sperre ausgeblendet; bestehende Unsichtbarkeitsregeln bleiben additiv, offene NTG am Original sperren nicht die Entwurfserstellung. Native Regression prüft die effektive View und direkte reguläre/fixe/prozentuale Rechnungsaktionen auf dem technischen Entwurf ohne neue Zeilen oder Rechnungen. Lokal: Syntax des geänderten Testausschnitts und 8 isolierte Sichtbarkeitsfälle + 2 Abbrechen-Prüfungen mit synthetischem XML erfolgreich, keine Odoo-View-Engine. Neue CI und GUI/Odoo.sh noch offen. Keine historische oder produktive Datenänderung, keine operative Projektaggregation oder vollständige revisionsübergreifende Abrechnung. [Nachweis](NATIVE_NTG_INVOICE_WIZARD_ROLE_19.0.5.178.101.md).


### 14.12.2026 – 19.0.5.178.102: Konditionsschutz bei Projekt-Bestellentwurfszusammenführung

Ausgang `07d7a55ddbe45693b1b465eff06ff9227d3a89d2`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests; 5 PostgreSQL-Prüfungen; 2 Mindestbestandsproben PASS). Separate native Aggregationsprobe weiterhin 7 statt 3. Der operative Zusammenführungsweg schützt jetzt auch Nicht-Lagerzusatzzeilen vor nativer Neuberechnung und vor Änderung der Bedarfsidentität. 7 isolierte Adaptertests bestanden; zwei bestehende native Regressionen erweitert; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung und keine native Mehrfachaggregation. [Nachweis](NATIVE_PROJECT_DRAFT_RELOCATION_19.0.5.178.102.md).


### 14.12.2026 – 19.0.5.178.103: Materialmatrix – eindeutige EK-Abweichungen

Ausgang `b0fc86d28c576cd38c2f14d8b1623264b882201f`: beide GitHub-Workflows success; 365 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsprüfungen erfolgreich. Separate Aggregationsprobe weiterhin 7 statt 3. Prozentabweichungen in allen drei Matrix-Tabellen erhalten die Vorzeichenfarbe; Excel-Regeln färben nur numerische Werte. Unbekannte Referenzen und Nullprozente bleiben neutral. Zwei lokale isolierte Testmethoden erfolgreich; native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine operative Projektaggregation. [Nachweis](MATERIAL_MATRIX_NUMERIC_DELTA_19.0.5.178.103.md).


### 14.12.2026 – 19.0.5.178.104: Transaktionsschutz nativer Bedarfsidentitäten

Ausgang `b1f113ede84baa676a2ac09baac1d01e089f5604`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsprobe weiterhin 7 statt 3. Native Positionsanlage sperrt die gemeinsame Bedarfsidentität vor der Duplikatprüfung auch bei unterschiedlichen RFQ-Köpfen; konfliktbehaftete oder fehlende Bedarfe werden abgewiesen. Acht neue und 14 bestehende isolierte Regressionen bestanden; native Kandidaten-CI, echte Paralleltransaktionen und Enterprise/GUI offen. Keine historische oder produktive Änderung, keine native Mehrfachaggregation. [Nachweis](NATIVE_REQUIREMENT_ROW_LOCK_19.0.5.178.104.md).


### 15.12.2026 – 19.0.5.178.105: Projektidentität im Beschaffungs-Dashboard

Ausgang `5e8ce535fdb89887074485d458adc75ba03e2e08`: Schnelltests 49412810532 und reguläre Community-Integration 49412810531 success; 1180 Python-Prüfungen einschließlich 6 übersprungener Fälle, 366 native Odoo-Tests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Die bestehende operative Beschaffungsliste zeigt Projekt-Nr. und tatsächlichen Projektnamen getrennt, der direkte Projektlink bleibt optional verfügbar; MA-Nr., Schrankanzahl, Kommissionierungszuständigkeit, Status, Mengenfortschritt und Aktionen bleiben erhalten. Lokal: Syntax der neuen Feld-/Methodenausschnitte, XML-Erweiterung, vier synthetische Chromium-Layouts mit und ohne Projektlink bei 1600/900 px sowie vier isolierte Zugriffsfälle am neuen Methodenkörper erfolgreich. Private Projekte bleiben ohne Berechtigungsaufweitung geschützt; native View-/Feld-/Rollenregression erweitert, Kandidaten-CI und Enterprise-/GUI-Abnahme offen. Keine historische oder produktive Änderung und keine native Mehrfachaggregation. [Nachweis](PROCUREMENT_DASHBOARD_PROJECT_IDENTITY_19.0.5.178.105.md).


### 15.12.2026 – 19.0.5.178.106: Technische Mengenänderung mit Kostenvorschau

Ausgang `958356f4ec7f4b4db8033bd82919c9d6fbf54dfd`: Schnelltests 49422969404 und reguläre Community-Integration 49422969479 success (1175 isolierte Python-Prüfungen bestanden, 6 übersprungen; 366 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsprobe weiterhin 7 statt 3. Bestehende technische Matrixdialoge bieten jetzt zusätzlich eine ausdrückliche Mengenänderung je ausgewählter Zuordnung mit Kosten vorher/nachher und Abweichung je Verteiler sowie bestätigtem Änderungsgrund. Gleiche Artikel in anderen Verteilern, EK und ursprüngliche Angebotsbasis bleiben unangetastet. Zehn lokale isolierte Prüfungen der neuen Methodenausschnitte erfolgreich; native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung und keine native Mehrfachaggregation. [Nachweis](MATERIAL_MATRIX_QUANTITY_PREVIEW_19.0.5.178.106.md).

### 15.12.2026 – 19.0.5.178.107: Exakte offene Liefermengen bis zur Buchungsmaske

Ausgang `b153cc1a336a1cec83c3e976d4bc9f253c1089b5`: Schnelltests 49434499185 und reguläre Community-Integration 49434499209 success (1178 isolierte Python-Prüfungen bestanden, 6 übersprungen; 76 JS-Prüfungen; 367 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsprobe weiterhin 7 statt 3. Wareneingangsübersicht, Bestellfilter und Buchungseinstiege benutzen exakte Lagereinheiten und die bestehende Bewegungsprüfung des Erfassungsdialogs. Native Mengen werden je Einzelbewegung gerundet abgeglichen; dadurch bleiben auch mehrere Kleinstlieferungen korrekt sichtbar. Bei einem 250er-Pack sind 249 erhaltene Stück nicht vollständig; ein offenes Stück bleibt buchbar. Unklare Historien blockieren neue Buchungseinstiege, exakte Wiederherstellung eines fehlenden, in der nativen Bestelleinheit nicht darstellbaren Teilpacks bleibt bewusst gesperrt. Elf lokale isolierte Prüfungen an rekonstruierten Methodenausschnitten bestanden; native Regression erweitert und neue native Regression ergänzt, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Buchungsänderung, keine native Mehrfachaggregation. [Nachweis](RECEIPT_OVERVIEW_EXACT_19.0.5.178.107.md).


### 15.12.2026 – 19.0.5.178.108: Fehlende Restwareneingänge in exakter Lagereinheit

Ausgang `ccd35720e75a14422fe08f594f71adb738ad3982`: Schnelltests 49443436079 und Community 49443436149 success (1189 Python-Prüfungen bestanden, 6 übersprungen; 76 JS-Prüfungen; 368 native Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS); separate Aggregationsprobe 7 statt 3. Bestehende gesperrte Recovery erhält einen exakten, nativen Erzeugungspfad ohne bereits offene Eingänge, bei vollständig abgeglichener direkter Historie. Kein Buchen bei Erzeugung, keine historische oder produktive Datenänderung, keine Rechteerweiterung. Neun lokale isolierte Prüfungen von drei rekonstruierten Methoden bestanden, native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine vollständige Aggregation oder Gesamtfreigabe. [Nachweis](RECEIPT_EXACT_RECOVERY_19.0.5.178.108.md).

### 15.12.2026 – 19.0.5.178.108: Regressionstest-Nachbesserung (keine Modulcodeänderung)

Ausgang `44ad0ac9d6fb640b301dac4d1f6f0612345ff7b7`: Schnelltests [49451059327](https://github.com/spreyer-prog/sab-p/actions/runs/49451059327) fehlgeschlagen (1199 Tests, 2 Errors, 6 übersprungen; veraltete Testdoppel akzeptieren den neuen Keyword-Parameter `exact_stock_quantity` nicht). Community [49451059341](https://github.com/spreyer-prog/sab-p/actions/runs/49451059341) success: 368 echte Odoo-Tests, 5 PostgreSQL-Prüfungen und 2 Mindestbestandsproben erfolgreich; separate native Aggregation unverändert KNOWN_FAIL_7_INSTEAD_OF_3. Beide Fehler lokal anhand des originalen Testskripts und des aus dem festen SHA rekonstruierten Methodenkörpers reproduziert (9 Tests, 2 Errors). Testdoppel korrigiert, sechs weitere Fälle für exakten Historienpfad, unvollständige Evidenz und Fehlerweitergabe; lokal 15/15 bestanden, Syntaxprüfung bestanden. Kein Eingriff in operative Methoden, Rechte, Buchungen oder Modulversion. Vollständige Kandidaten-CI separat zu prüfen. GitHub-Connector nutzbar; kein vollständiger lokaler Checkout (DNS für github.com fehlgeschlagen), kein lokales Odoo, Chromium-Navigation ohne authentifizierte Sitzung nach Zeitlimit abgebrochen, DNS für www.odoo.sh fehlgeschlagen; keine aktuelle Build-ID/Enterprise-Logs/GUI-Abnahme. Kein Merge oder Produktivzugriff. Nächster fachlicher Schwerpunkt bleibt native Mehrfachaggregation mit durchgängiger mengenbezogener Projekt-/Lagerallokation; keine vollständige Abnahme.


### 15.12.2026 – 19.0.5.178.109: Keine automatische Wiederverarbeitung historischer Lagerbewegungen

Ausgang `0855193f75c1239362aa4642fde1f5191c89fb8d`: Schnelltests 49458248070 success (1199 bestanden, 6 übersprungen, JS success); letzter Modulcode 44ad0ac9 mit Community 49451059341 success (368 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS; Aggregation weiterhin 7 statt 3). Drei operative Lager-/Retouren-Finalizer begrenzen automatische Spiegelung und Bedarfsstatus auf neu abgeschlossene Bewegungsidentitäten. Acht isolierte Prüfungen bestanden (Ausgang vier Failures); native Teil-/Rest-/Retourenregression ergänzt, Kandidaten-CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine operative Mehrfachaggregation. [Nachweis](STOCK_BOOKING_BOUNDARY_19.0.5.178.109.md).


### 15.12.2026 – 19.0.5.178.109: Isolierte Testharness-Korrektur

Ausgang `d58ba1d59c88abf5f526ff0e0671e186148183ed`: Schnelltests [49465698158](https://github.com/spreyer-prog/sab-p/actions/runs/49465698158) failure (1213 Python-Tests, 1 Failure, 1 Error, 6 übersprungen; Syntax/JS success). Die tatsächlichen Logs belegen einen nicht geladenen Snapshot-Helfer im Retouren-Testdoppel sowie eine veraltete AST-Annahme zur ersten Anweisung der Buchungsaktion. [Community 49465698154](https://github.com/spreyer-prog/sab-p/actions/runs/49465698154) success: 369 native Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Lokal beide Fehler in zwei rekonstruierten Testdateien (Original-Blob-SHAs identisch) und relevanten Modellquellen reproduziert (24 Tests, 1 Failure, 1 Error); korrigiert, zusätzlich zwei Retourenfälle (wiederholte Buchungsaktion, historische inkonsistente Zuordnung ohne Wiederverarbeitung); 26/26 bestanden, Syntaxprüfung bestanden. Der Guard-Vertrag erlaubt ausschließlich den konkret geprüften lesenden Snapshot vor der positiven Mengenprüfung, keine beliebige Voraktion. Kein Eingriff in operative Methoden, Modulversion, Rechte oder Buchungen. Kandidaten-CI separat zu prüfen. Odoo.sh-DNS und direkter Git-Zugang fehlgeschlagen, Chromium-Navigation ohne authentifizierte Sitzung nach Zeitlimit abgebrochen, keine lokale Odoo-Laufzeit. Offener PR #1 unangetastet, keine Produktivdaten/kein Merge/Force-Push. Vollständige Abnahme und native Mehrfachaggregation bleiben offen.


### 15.12.2026 – 19.0.5.178.110: Abgeglichene Bestellmengen in Projekt, Materialbedarf und Matrix

Ausgang `36cf78df203e3313e546c23cdb32b0820cd6e4cf`. Schnelltests [49473835199](https://github.com/spreyer-prog/sab-p/actions/runs/49473835199) success (1215 ausgeführt, 6 übersprungen; JS success); letzter operativer Modulstand [Community 49465698154](https://github.com/spreyer-prog/sab-p/actions/runs/49465698154) success (369 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben; separate Aggregation weiterhin KNOWN_FAIL_7_INSTEAD_OF_3). Die bestehende operative Wareneingangsprüfung wird nun auch für die lesenden Projekt-/Bedarfsanzeigen verwendet. Die Matrix erhält bei unplausibler Mengenhistorie den Hinweis „Mengenprüfung erforderlich“, bei weiterhin eindeutiger Bestellidentität bleiben Bestellnummer und Liefertermin sichtbar. Kein Sudo, keine neue ACL, keine Buchungs-/Retourenänderung und keine Historienkorrektur. Lokale isolierte Prüfung: 17/17 Mengen-/Anzeigeprüfungen und 9/9 Matrixprüfungen erfolgreich (Ausgangsnachstellung 9 Failures, 1 Error bei 17 und 1 Failure bei 9). Native synthetische Regression ergänzt; neue CI, Odoo.sh/GUI noch nicht nachgewiesen. [Nachweis](REQUIREMENT_RECEIPT_RECONCILIATION_19.0.5.178.110.md). Vollständige Abnahme, Projektaggregation und revisionsübergreifende Abrechnung bleiben offen.


#### 15.12.2026 – CI-Nachprüfung .110 (nur Tests)

Schnelltests [49485059494](https://github.com/spreyer-prog/sab-p/actions/runs/49485059494), Ausgang `ab5b80c73488a8f60a80d65cd36f88eb503895de`: JavaScript success, Python 1234 Tests, 19 Errors, 6 übersprungen. Tatsächlicher Fehler in zwei älteren AST-Testadaptern: fehlender neuer Helfer im Test-Namespace. Beide lokal mit 2 bzw. 17 Errors reproduziert, die Testumgebung auf den neuen lesenden Pfad umgestellt und die fachlich nun ausdrücklich ungültige negative Netto-Menge als Prüfhinweis statt als scheinbar offenen gültigen Bedarf getestet. Lokaler Nachweis 11/11 und 15/15, neue Mengenprüfung 17/17 sowie Matrix 9/9 (zusammen 52/52) erfolgreich; Python-Syntaxprüfung der Testdateien erfolgreich, exakte Git-Blobs der beiden Korrekturen geprüft. Keine Modulcodeänderung oder Versionsanhebung. Native Integration [49485059450](https://github.com/spreyer-prog/sab-p/actions/runs/49485059450) beim Korrekturzeitpunkt noch laufend; Protokollabruf vor Abschluss 404. Neuer Schnelltest noch zu verifizieren; keine Odoo.sh-/GUI-Abnahme.


#### 15.12.2026 – native Fixture-Nachprüfung .110

Schnelltests des Testkorrektur-SHA `d0c8cf5436a716d89b157474d96929fddd796c0d`: [49485414674](https://github.com/spreyer-prog/sab-p/actions/runs/49485414674) abgeschlossen/success; tatsächlicher Python-Log 1234 Tests, davon 6 übersprungen (1228 erfolgreich), JS-Job success. Community-Modulcode-SHA ab5b80c73488a8f60a80d65cd36f88eb503895de: [49485059450](https://github.com/spreyer-prog/sab-p/actions/runs/49485059450) fehlgeschlagen: 1 Failure, 0 Errors bei 370 nativen Tests. Log 07:11:04 UTC: die neu ergänzte synthetische Probe hat die gespeicherte Mengenprüfanzeige nach direkter SQL-Manipulation ohne ORM-Abhängigkeitsneuberechnung geprüft; diese war noch False. Keine Bestätigung der nachfolgenden Assertions dieser Methode. Nur die synthetische Testfixture korrigiert: gespeicherte Anzeige nach künstlicher Änderung und Rücksetzung explizit neu berechnen, Rohwert weiter prüfen, alle Projekt-/Bedarfs-/Matrix-/Rollen-Assertions erhalten. Methodenausschnitt lokal syntaxgeprüft, keine native lokale Reproduktion. Operativer Modulcode/Modulversion unverändert. Native CI für die korrigierte Testfixture erneut erforderlich, kein Erfolg vorweggenommen.


### 15.12.2026 – 19.0.5.178.111: einheitliches Mengenraster im direkten Wareneingang

Ausgang `d99efab11c6e5fbb3fec818c14b463f7bde03959`: Schnelltests 49485932645 und Community 49485932549 success (1228/1234 Python, 6 übersprungen; 370 native Tests; 5 PostgreSQL-Prüfungen; 2 Mindestbestandsproben). Separate native Bestellaggregation weiterhin 7 statt 3. Gemeinsames begrenztes Mengenraster für Buchungsart, Übermengenanzeige, Mengenprüfung und Verteilung direkter Bewegungen; echte Übermengen/ungültige Einheiten weiter gesperrt. 13 lokale Kandidatenprüfungen erfolgreich (Ausgang: 6 Failures, 2 Errors). Native Meterrollen-Teil-/Restregression ergänzt, Kandidaten-CI und Odoo.sh/GUI offen. [Paketnachweis](RECEIPT_ENTRY_GRID_19.0.5.178.111.md).


### 15.12.2026 – 19.0.5.178.112: operative Auslieferungsfreigabe (Teilpaket Punkt 5)

Projektliste/-detail öffnet die Verteiler-Fertigungsaufträge mit geprüftem Freigabestatus. Projektleitung erteilt die ausdrückliche Auslieferungsfreigabe mit Benutzer/Zeitpunkt unter Rollen- und Zeilensperren; keine Buchung, kein Versand, kein Kundenlieferschein. 11 isolierte lokale Prüfungen erfolgreich, zwei native Regressionen ergänzt. Kandidaten-CI, Odoo.sh und GUI offen. Native Lieferidentität, Mengen, Teil-/Sammellieferungen und PDF bleiben offen; Bestellaggregation weiterhin 7 statt 3. [Paketnachweis](CABINET_DISPATCH_RELEASE_19.0.5.178.112.md).

### 15.12.2026 – 19.0.5.178.113: Schrankidentität und Fertigungsabschlussgrenze

Ausgang `580e92fe9e7e6c34d378a08f88b240e56557cf6f`: beide GitHub-Workflows success (373 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS); separate Aggregation weiterhin 7 statt 3. Beauftragte Schrankmenge und Verteilername in vorhandener Auslieferungsfreigabe sichtbar; nicht ganzzahlige/ungültige Stückzahlen blockieren Freigabe. Geschlossene Fertigung gegen direkte Schrittanlage, Löschung und Umhängen geschützt, gemeinsamer Transaktionsschutz mit Abschluss; bestehende sudo-Migration nur für Zuordnungsmetadaten. Sechs lokale isolierte Prüfungen erfolgreich, native Freigaberegression erweitert; Kandidaten-CI, echte Paralleltransaktionen und Odoo.sh/GUI noch offen. Keine Lieferung gebucht, keine Historie verändert. [Nachweis](CABINET_DISPATCH_SCOPE_19.0.5.178.113.md).


### 15.12.2026 – 19.0.5.178.114: unveränderlicher Umfang der Auslieferungsfreigabe

Ausgang `c8a6580ae9337c1caa26e53ae04b5339cd218fc7`: Schnelltests [49501043699](https://github.com/spreyer-prog/sab-p/actions/runs/49501043699) und Community [49501043758](https://github.com/spreyer-prog/sab-p/actions/runs/49501043758) erfolgreich; 1258/1264 Python-Prüfungen (6 übersprungen), 373 native Odoo-Tests, fünf PostgreSQL-Prüfungen und zwei Mindestbestandsproben. Separate native Aggregationsdiagnose weiterhin 7 statt 3. Neue Auslieferungsfreigaben halten die exakte Auftrags-/Projekt-/Schrank-/Produktidentität und ganzzahlige Schrankmenge gemeinsam mit dem bisherigen Freigabedatum und Benutzer fest. Freigegebener Verteiler und Menge werden im Formular angezeigt, Menge auch in der Liste. Fehlende oder abweichende Freigabeumfänge erhalten einen Prüfstatus statt einer stillschweigenden aktuellen Freigabe. Frühere Genehmigungen werden nicht automatisch nachgetragen oder überschrieben. Lokal fünf isolierte Testmethoden bestanden, drei Verhaltensfälle auf dem rekonstruierten Ausgangspfad reproduziert; echte native Regression erweitert, Kandidaten-CI und GUI/Odoo.sh noch offen. Keine Lieferung gebucht, keine Änderung historischer Belege. Einzelne fertiggestellte Exemplare, native Lieferidentität, Teil-/Sammellieferungen und PDF bleiben offen. [Nachweis](CABINET_DISPATCH_SNAPSHOT_19.0.5.178.114.md).

### 15.12.2026 – Kunden-Lieferentwürfe 19.0.5.178.115

Native Lieferentwürfe aus der Projektmaske für freigegebene Verteiler, Teil-/Sammelentwürfe, Storno und expliziter Fertigproduktbezug. Tatsächliche Lagerbuchung bleibt gesperrt. Keine vollständige Abnahme; native Kandidaten-CI, PDF/GUI und tatsächliche Auslieferung/Retouren offen. [Umsetzung und Grenzen](CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).

### 15.12.2026 – 19.0.5.178.118: Lieferentwurf direkt aus Projektliste und native Druckregression

Basis `d7206a5950853d399e6eca8d512c2225ce7fd909`: Schnelltests 49526323382 success (1269 bestanden, 6 übersprungen), Community 49526323369 failure (1 Error von 374, KeyError report_name beim nativen Layout-Konfigurator). Der Standard-Druckdialog bleibt erhalten; native Regression prüft beide Aktionspfade und QWeb-HTML. Kompakte Listenaktion und rollenabhängige Sichtbarkeit in Liste/Formular, zwei lokale fragmentbasierte Prüfungen bestanden. Kandidaten-CI, PDF/GUI und tatsächliche Auslieferung bleiben offen. [Nachweis](CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).


### 15.12.2026 – 19.0.5.178.119: Liefersperre bei ungeklärter nativer Kundenhistorie

Basis `104d3d0e3b9352235681598d70e519f371d81eee`: Schnelltests [49533742562](https://github.com/spreyer-prog/sab-p/actions/runs/49533742562) success (1271 bestanden, 6 übersprungen), Community [49533742543](https://github.com/spreyer-prog/sab-p/actions/runs/49533742543) success (374 native Tests ohne Failures/Errors einschließlich Lieferentwurf, QWeb-HTML und Storno, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS). Separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Native, nicht stornierte Kundenbewegungen ohne Verteileridentität werden über Firmen-/Auftragsbezug (exakte Herkunft bzw. vorhandene native Verkaufsreferenzen) vor Entwurfserstellung geprüft. Übersicht zeigt Prüfhinweis, keine auswählbare Menge; serverseitiger erneuter Check auch bei altem Dialog. Keine automatische historische Zuordnung, kein Buchen oder Verändern bestehender Bewegungen. Zwei lokale isolierte Tests des neuen Helfers (optionale sale_stock-Felder, Domainumfang, kein Auftrag) erfolgreich; echte native Regression mit fremdem bzw. passendem Ursprung und Storno ergänzt. Kandidaten-CI noch offen. Das Fehlen solcher Treffer beweist keine vollständige historische Liefermenge; nicht referenzierte Altlieferungen und zeitgleiche native Fremdprozesse bleiben gesondert zu prüfen. Auslieferungsbuchung weiterhin gesperrt. Kein lokaler vollständiger Checkout/Odoo; GitHub-API verfügbar, DNS github.com/www.odoo.sh fehlgeschlagen, Chromium nach 12 Sekunden ohne DOM beendet; keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs. GUI/PDF/Bestands-/Retourenabnahme offen. Keine Produktivdaten, kein Merge. [Details](CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).


### 15.12.2026 – 19.0.5.178.120: erneute Prüfung bestehender Lieferentwürfe vor Druck

Basis `e52f3d13821e907d387e633d8aedb034c3401f5f`: Schnelltests [49543912254](https://github.com/spreyer-prog/sab-p/actions/runs/49543912254) success (1273 bestanden, 6 übersprungen), Community [49543912341](https://github.com/spreyer-prog/sab-p/actions/runs/49543912341) success (374 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsdiagnose KNOWN_FAIL_7_INSTEAD_OF_3. Bestehende Lieferentwürfe wurden bisher lediglich auf Entwurfsstatus geprüft und konnten nach einer Änderung der Freigabe, Lieferadresse, Fertigproduktkennzeichnung oder ungeklärter nativer Kundenbewegung weiter gedruckt werden. Der neue gemeinsame, lesende Prüfpfad kontrolliert vor Druck Auftrag, Firma, Lieferadresse, Freigabeumfang, eindeutige Bewegungen, Produkt/Einh., Mengen und zugeordnete bzw. unklare native Historie. Direkter QWeb-Aufruf rendert bei einem Prüfhinweis ausschließlich einen Sperrhinweis ohne Lieferscheinpositionen. Native Regression erweitert: geändertes Fertigprodukt und neu hinzugekommene unklare Kundenhistorie, Druck und direkter HTML-Aufruf, erneute Freigabe nach Auflösung des Konflikts. Neun lokale isolierte Prüfungen des Kandidatenmethodenrumpfs bestanden; vier alte Druckguard-Verhaltensfälle mit Testdoppeln reproduziert. Syntaxprüfung der lokal rekonstruierten Fragmente bestanden; vollständiger Checkout/Odoo fehlen. Kandidaten-CI, PDF/GUI und tatsächliche Auslieferungsbuchung bleiben offen. Kein historischer Eingriff, keine Produktivdaten. GitHub-API verfügbar, direkte DNS-Auflösung github.com/www.odoo.sh fehlgeschlagen, Chromium nach 12 Sekunden ohne DOM beendet, keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs. PR #1 unangetastet. Keine vollständige Abnahme.


Nachtrag zur Version .120: Schnelltests [49555202283](https://github.com/spreyer-prog/sab-p/actions/runs/49555202283), Job 152579790373, meldeten einen Fehler von 1288 Tests (6 übersprungen). `HistoryReview.test_empty_order_no_search`: dem isolierten Testdouble fehlte nach Extraktion des gemeinsamen lesenden Helfers das reale ORM-Attribut env. Lokal mit dem neuen Wrapper reproduziert; Testdouble mit leerem env korrigiert, weiterhin kein Suchzugriff. Alle neun neuen Review-Tests in CI ohne Fehler. Nur Test/Dokumentation geändert, Modulversion bleibt .120. Native Integration des Modulcommits 0b2a1c10 noch separat prüfen.


### 15.12.2026 – 19.0.5.178.121: operativer Fertigprodukt-Bestandscheck im Lieferentwurf

Ausgang `9376b475091d58bd710234e78932e4352646dff9`: Schnelltests [49555388012](https://github.com/spreyer-prog/sab-p/actions/runs/49555388012) success (1282 bestanden, 6 übersprungen). Native Community-Integration des unveränderten Modulcodes `0b2a1c10369a017f8c95bf2628def1a55922c3c3`, [49555202066](https://github.com/spreyer-prog/sab-p/actions/runs/49555202066) success: tatsächliches Log 374 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Lieferentwurf zeigt den realen firmeneigenen verfügbaren Fertigproduktbestand im gewählten einstufigen Auslieferungslager, die zusammengefasste Nachfrage und Fehlmenge in ganzen Stück je Produkt; vorhandene native Reservierungen abgezogen, Fremdeigentum, andere Firmen und nicht-interne Lagerorte ausgeschlossen. Aktualisierungsaktion im vorhandenen Formular, keine sudo-Abfrage der Quants, keine Rechteerweiterung. Mehrere Verteiler desselben Produkts werden einmal aggregiert. Fünf lokale isolierte Prüfungen des neuen Methodenfragments bestanden, Syntaxprüfung der neuen Methoden- und Testfragmente bestanden. Neue native synthetische Regression mit tatsächlichen Quants, reservierter Menge, Konsignationsbestand und unverändertem Entwurf ergänzt; Kandidaten-CI separat prüfen. Kein vollständiger lokaler Checkout oder Odoo-Laufzeit. Odoo.sh-DNS fehlgeschlagen, Chromium nach 15 Sekunden ohne DOM beendet, keine authentifizierte Sitzung/Build-ID/Enterprise-Logs. Die Anzeige ist keine Reservierungs- oder Auslieferungsfreigabe; tatsächliche Buchung, Retouren, PDF/GUI-Abnahme und native Bestellaggregation bleiben offen. Keine historischen oder produktiven Buchungen, kein Merge. PR #1 unangetastet.


### 15.12.2026 – 19.0.5.178.122: native Fertigproduktreservierung für Lieferentwürfe

Ausgang `2d63439c8580880e30fddd4a754bb37860371bc4`: Schnelltests [49568985889](https://github.com/spreyer-prog/sab-p/actions/runs/49568985889) und Community [49568985866](https://github.com/spreyer-prog/sab-p/actions/runs/49568985866) success. Tatsächliche Logs: 1287 Python-Prüfungen bestanden, 6 übersprungen; 76 JS-Prüfungen; 374 echte Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS. Separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Lieferentwurf erhält die explizite Aktion „Fertigprodukte reservieren“ (Projektleitung und Lagerrolle), native stock.move-Bestätigung ohne Merge oder Beschaffung und native Reservierung innerhalb eines Savepoints. Keine Buchung. Nur exakte, vollständige firmeneigene, ungepackte und ungetrackte Reservierung; bei fehlender Menge oder Fremdeigentum vollständiger Rollback. Native Stornierung gibt die Reservierung frei, direktes Bearbeiten/Entreservieren/Buchen bleibt gesperrt. Entwurfsreport unterscheidet reservierten Zustand von tatsächlicher Lieferung. Bestehende native synthetische Regression um Konkurrenzentwurf, Bestandsmangel, gleiche Produkte verschiedener Verteiler, Wiederholung, Storno und direkte Buchungssperre erweitert. Sechs lokale isolierte Prüfungen der Kandidaten-Helfer erfolgreich; kein vollständiger lokaler Checkout oder Odoo-Laufzeit. Kandidaten-CI und GUI/Rollen/PDF gesondert nachweisen. GitHub-API verfügbar, direkter Git/DNS fehlgeschlagen, Chromium ERR_BLOCKED_BY_ADMINISTRATOR; keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs. Keine historischen/produktiven Buchungen, kein Merge. Operative Auslieferungsbuchung und Retouren weiterhin bewusst gesperrt. PR #1 unangetastet.


### 15.12.2026 – 19.0.5.178.123: Stornierung reservierter Kunden-Lieferentwürfe

Ausgang `4deca5bb4caa5b836164ca3fa8db2cc310df892f`: [Schnelltests 49581404082](https://github.com/spreyer-prog/sab-p/actions/runs/49581404082) success; [Community 49581403799](https://github.com/spreyer-prog/sab-p/actions/runs/49581403799) failure: 0 failed, 1 error(s) of 374 tests. Tatsächlicher Fehler beim Storno des reservierten dritten Lieferentwurfs in `test_native_cabinet_delivery_draft_selection_partial_and_cancel`, Aufruf `stock.move._action_cancel` / `picked=False`. Der am SHA abgerufene Quelltext lässt das Zurücksetzen des Move-Flags bereits zu; die Logzeile stimmt nicht exakt mit dem abgerufenen Methodenrumpf überein. Odoo-19-Quelltext `_inverse_picked` bestätigt den zusätzlichen Schreibzugriff auf reservierte `stock.move.line`-Flags, den die vorherige SAB-P-Zeilensperre verweigert. Korrektur: interner Stornokontext auf exakte Move-IDs begrenzt; nur `picked=False` auf offenen zugehörigen Move-Lines zugelassen, native Entreservierung/Unlink ebenfalls auf diesen Scope begrenzt. Keine Buchungs-, Mengen-, Produkt- oder historische Änderungsfreigabe. Fünf lokale isolierte Prüfungen der Kandidaten-Methodenkörper mit Testdoppeln bestanden; zwei davon scheitern mit unveränderter vorheriger Line-Write-Sperre. Bestehende native Regression erweitert: direkte Flag-/Mengenänderung gesperrt, Storno gibt genau die zugehörigen Reservierungen frei und entfernt ausschließlich ungebuchte Reservierungszeilen. Native Kandidaten-CI noch separat nachweisen; keine vollständige lokale Odoo-Laufzeit. GitHub-API verfügbar, direkter Git/DNS fehlgeschlagen, Chromium ERR_BLOCKED_BY_ADMINISTRATOR; keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs. Kein Zugriff auf produktive Daten. Tatsächliche Kundenauslieferung, Retouren, PDF/GUI-Abnahme und native Bestellaggregation bleiben offen. PR #1 unverändert, kein Merge.


### 15.12.2026 – 19.0.5.178.124: native Auslieferung und vollständige Gegenbuchung (Kandidat)
Ausgang `8fdecae5205847a6cf4ce821358c39e98bfcd99a`: Schnelltests [49595263041](https://github.com/spreyer-prog/sab-p/actions/runs/49595263041) und Community [49595262841](https://github.com/spreyer-prog/sab-p/actions/runs/49595262841) success. Tatsächlicher Community-Log: 374 Tests ohne Fehler, 2 Mindestbestandsproben PASS, separater Aggregationsbefund KNOWN_FAIL_7_INSTEAD_OF_3. Neuer zusammenhängender Kandidat: explizite Buchungsaktion für exakt reservierte, einstufige Fertigproduktlieferung; native button_validate, keine Kontextumgehung, mengen- und rollenbezogene Sperren, Nachweis und Belegsnapshot. Vollständige Rücknahme eines gebuchten Lieferscheins über getrennt vorbereitete native Gegenbewegungen mit origin_returned_move_id; erst tatsächliche Gegenbuchung öffnet den Freigabeumfang erneut. Keine Teilretouren einzelner Lieferscheinpositionen, keine Serien-/Chargen-/Mehrstufenrouten. Kein automatischer Kundenversand. Native synthetische Regression ergänzt: Bestand, Buchungsnachweis, Wiederholung, Rücknahme, Netto-Liefermenge und HTML-Beleg. Sechs lokale isolierte Prüfungen des neuen Mengenrechenkerns erfolgreich; kein vollständiger lokaler Checkout oder Odoo-Laufzeit. **Kandidaten-CI und Odoo.sh/GUI noch nicht nachgewiesen; keine Produktivfreigabe.** DNS github.com/www.odoo.sh fehlgeschlagen, Chromium ohne Seitenabruf, keine authentifizierte Sitzung/Build-ID/Enterprise-Logs. Keine historischen/produktiven Buchungen, kein Merge. Bestellaggregation und übrige Abnahmepunkte bleiben offen.


### 15.12.2026 – 19.0.5.178.125: Korrektur des Auslieferungs-Kandidaten
Ausgang `4705b8df4f7615401605bc48fa4467421d322350`: Schnelltests [49608489643](https://github.com/spreyer-prog/sab-p/actions/runs/49608489643) rot: 1309 Tests, 9 Errors ausschließlich im bisherigen isolierten ExistingDraftReview-Testdouble (return_id und neuer History-Adapter nicht abgebildet), 6 übersprungen; JavaScript erfolgreich. Native Kandidaten-Community [49608489663](https://github.com/spreyer-prog/sab-p/actions/runs/49608489663) beim Abruf noch laufend. Testdouble angepasst, keine Absenkung der eigentlichen Assertions. Zusätzlich muss schon vor der Auslieferungsbuchung eine eindeutig konfigurierte direkte native Rücknahmeroute in dasselbe Firmenlager existieren, nicht erst beim Rücknahmeversuch. Native Negativregression ergänzt (fehlende Rücknahmeroute, unveränderter Bestand, keine Buchung). Diese Version ist weiterhin ein noch nicht nativ abgenommener Kandidat; keine Produktivfreigabe. Teilretouren einzelner Lieferscheinpositionen und native Bestellaggregation bleiben offen.


### 15.12.2026 – 19.0.5.178.126: native Buchungskorrektur für terminale Bewegungen
Ausgang `52f52ff8f784ced61e1915229d00bb0b9506713b`: [Schnelltests 49608764250](https://github.com/spreyer-prog/sab-p/actions/runs/49608764250) success, [Community 49608764141](https://github.com/spreyer-prog/sab-p/actions/runs/49608764141) failure, Job 152773318253: 0 failed, 1 error(s) of 374 tests. Tatsächlicher Stacktrace: TestCabinetFirstBom.test_native_cabinet_delivery_draft_selection_partial_and_cancel → action_sab_book_cabinets → native stock.move._action_done → _push_apply → move.move_dest_ids = [Command.unlink(...)] → SAB-P write-Sperre. Der geprüfte Odoo-19-Quelltext schreibt auch bei fehlenden Folgemoves eine leere Kommandoliste. Korrektur lässt ausschließlich diese leere Liste auf bereits leeren Folgeverknüpfungen innerhalb des exakten internen Buchungsscopes zu. Keine Freigabe echter Link-/Mengenänderungen, keine direkte Bearbeitung, keine Änderung von historischen Datensätzen. Lokaler rekonstruierter Methodenrumpf: fünf isolierte Prüfungen bestanden, Ausgang ein reproduzierter Fehler bei der leeren nativen Schreiboperation; fünf entsprechende Repository-Regressionen ergänzt und native direkte Schreibsperre vor/nach Auslieferung ergänzt. Kein vollständiger lokaler Checkout oder Odoo-Laufzeit. Kandidaten-CI noch nachweisen. GitHub-API verfügbar; direkter Git/DNS fehlgeschlagen, Chromium-Navigation im isolierten Profil nach 15 Sekunden ohne Seitenabruf beendet, kein authentifizierter Odoo.sh-Zugang, keine aktuelle Build-ID/Enterprise-Logs/GUI-Abnahme. PR #1 unangetastet, kein Merge/Force-Push/Produktivzugriff. Teilretouren und native Bestellaggregation bleiben offen; keine vollständige Abnahme.
