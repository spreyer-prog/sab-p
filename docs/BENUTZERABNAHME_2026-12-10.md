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
