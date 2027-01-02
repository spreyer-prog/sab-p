# SAB-P Suite V1 – Produktivsetzungs- und Abnahmecheckliste

**Statusabgleich 21.11.2026:** Die frühere grüne Odoo.sh-Abnahme betrifft **nur** Modulversion `19.0.5.35.0`. Letzter Commit mit Odoo-Moduldateien: `44eb6eb20a2760df701d106b622718590980926e` (29.10.2026), Modulversion `19.0.5.113.0`. Der zuvor genannte Commit `5b1eb8e` änderte ausschließlich die Roadmap und ist **kein** Modulcode-Commit. Für diesen Stand ist **kein grüner Odoo.sh-Build nachgewiesen**; der Commit besitzt keinen `ci/odoo.sh (dev)`-Status und die Odoo.sh-Buildlogs sind nicht verfügbar. Die isolierten GitHub-Schnelltests ersetzen kein Odoo-Upgrade. Historische `[x]`-Nachweise sind keine Freigabe der aktuellen Version. Siehe `docs/BUILD_STATUS.md`.

Legende:
- `[x]` historisch technisch im Code/Test abgedeckt bzw. für den ausdrücklich genannten älteren Green Build nachgewiesen; **nicht automatisch aktuell abgenommen**,
- `[ ]` für den aktuellen Entwicklungsstand noch nicht nachgewiesen oder fachlich/praktisch offen.

## A. Technische Abnahme

- [ ] Odoo.sh-Build des **aktuellen Modulcode-Stands `44eb6eb`** erfolgreich und mit SHA nachgewiesen; zusätzlich den jeweils aktuellen Git-Branch-Head zuordnen.
- [ ] Aktuelle Modulversion `19.0.5.113.0` durch echtes Odoo.sh-Upgrade und Integrationstests grün bestätigt.
- [ ] `ci/odoo.sh (dev)` für den aktuellen Entwicklungscommit vorhanden bzw. aktueller Odoo.sh-Buildlog direkt geprüft.
- [x] Historischer Stand `19.0.5.35.0` war durch Odoo.sh grün bestätigt; diese frühere Abnahme gilt nicht für `19.0.5.113.0`.
- [ ] Modul `sab_project` auf einer bestehenden, produktionsnahen Datenbank explizit als Upgrade testen.
- [ ] Odoo.sh-Buildlog und SAB-P-Integrationstests für `19.0.5.113.0` ohne Failures und Errors nachgewiesen.
- [ ] Aktuelles Odoo.sh-Buildlog auf SAB-P-Warnings geprüft.
- [ ] Vier ORM-Warnungen aus Odoo.sh-Build `43534176` nach Korrektur `19.0.5.132.0` nicht mehr vorhanden; direkte und Legacy-Artikelrelationen, gleiche Transaktion, Gelb-Grenzänderung und Produktwechsel prüfen. Siehe `docs/MATERIAL_SIGNAL_DEPENDENCIES_19.0.5.132.0.md`.
- [x] Im historischen Härtungsbuild `19.0.5.35.0` wurden die damals festgestellten 1 Failure / 2 Errors behoben und ein grüner Build dokumentiert.
- [x] Im damaligen vollständig geprüften Buildlog wurden keine SAB-P-bezogenen Warnings festgestellt.
- [x] Automatisierter End-to-End-Test vorhanden; aktueller Stand bindet einen echten aktiven SAB-P Mitarbeiterzugang und Arbeitsbereiche ein.
- [x] Keine ungewollte Änderung an `main`.
- [x] Stabiler Code-Referenzpunkt vor V1-Merge dokumentiert: `main` Commit `28056e70766fdbb9072b23b2a9679dcdb307a902`; Rollback-Vorgehen in `docs/ROLLBACK_PLAN.md` festgehalten.
- [ ] Datenbankbackup unmittelbar vor Produktivupgrade vorhanden.
- [ ] Rollback auf letzten stabilen `main`-Stand organisatorisch und technisch praktisch verifizieren.

## B. Nummernkreise

- [ ] Projektpräfix für Produktivbetrieb fachlich final bestätigen.
- [ ] Jahresdarstellung für Produktivbetrieb fachlich final bestätigen.
- [ ] Projektstellenanzahl für Produktivbetrieb fachlich final bestätigen.
- [ ] Angebotsstellenanzahl für Produktivbetrieb fachlich final bestätigen.
- [ ] Startnummer für Produktivbetrieb fachlich final bestätigen.
- [ ] Vorhandene Altprojekte ohne SAB-P Nummer für die reale Datenbank bewerten/nachnummerieren.
- [x] Automatischer Test: neues Projekt erhält erwartete `Axx.xxxx` Nummer.
- [x] Automatischer Test: erstes/zweites Angebot erhalten `-01`/`-02`.
- [x] Automatischer Test: Kalenderjahreswechsel führt zu getrenntem Jahreszähler und Reset `A26.000x` → `A27.0001`.
- [x] Automatischer Test: Präfix, Jahr, Trennzeichen, Stellen und Startnummer sind konfigurierbar.
- [x] Projektnummer ist in der SAB-P Projektübersicht verpflichtend erste Spalte.
- [x] Projektnummer ist zusätzlich in der normalen Odoo-Projektliste eingebunden.

## C. Kalkulation

- [ ] Schrankzeilen `19.0.5.157.0`: nur LV-Position und Name im Kopf bearbeitbar; Speichern/Kopieren, Freigabesicherheit, hellgraue Eingaben und durchgehend graue Abschlusszeile mit Maus/Tab sowie vorhandenen Spalteneinstellungen prüfen. Leere Einkaufszusammenfassung erklärt fehlende Technikschritte, ohne automatisch zu erzeugen/freizugeben. Siehe `docs/SCHALTPLAN_SCHRANKZEILEN_2026-12-09.md`.
- [ ] Globale Kalkulationsfaktoren fachlich freigegeben.
- [ ] Änderungsfreigabecode für Produktivbetrieb gesetzt und nur berechtigten Personen bekannt.
- [ ] Musterprojekt aus Alt-Excel 1:1 in Odoo nachgerechnet.
- [ ] Material-EK stimmt im realen Musterprojekt.
- [ ] Mechanik-/Verdrahtungs-/Prüfzeiten stimmen im realen Musterprojekt.
- [ ] Kalkulationsfaktoren fachlich geprüft.
- [ ] Kalkulatorischer Netto-Richtwert gegen Altsystem bewertet.
- [x] Snapshot-Verhalten mit nachträglicher Stammdatenänderung automatisiert geprüft.

## D. DATANORM

- [ ] Vollständiges reales ABB-DATANORM-Paket praktisch importieren.
- [x] Wiederholungsimport und Schutz technischer SAB-P Werte automatisiert geprüft.
- [ ] Lieferanten-EK-Freigabe praktisch mit realem Lieferanten prüfen.
- [ ] Z-Sätze im realen Paket identifizieren.
- [ ] Falls Z-Sätze/NE-Metall preiswirksam benötigt werden: fachliche Regel dokumentieren und umsetzen.

## E. Einkauf und Lager

- [ ] Lieferantenzuordnung `19.0.5.161.0` im Entwicklungsbrowser: Fehlermeldung durch Nachfrage ersetzen, nach Bestätigung tatsächliche Lieferantenliste ohne weiteren Klick für den festen Artikel öffnen, danach Kostenvergleich mit vollständiger ursprünglicher Auswahl. Dialogtitel mit Artikel, Abbrechen ohne sofortige Wiederöffnung, „Weiteren Lieferanten auswählen“ für Folgeartikel, keine automatische Übernahme prüfen. Direkte Gruppenaktion vor Einkaufsfreigabe/bei Bestellmenge null, reine Einkaufsrolle, Meter/Kilogramm und ausdrücklichen Nullpreis bleiben separate Abnahmepunkte. Siehe `docs/LIEFERANTENZUORDNUNG_IM_EINKAUF_2026-12-09.md`.
- [x] Einkaufsbedarf aus freigegebener Stückliste automatisiert geprüft.
- [x] Optionale Positionen werden nicht automatisch disponiert.
- [x] Wareneingang erzeugt genau einen Lagerzugang.
- [x] Reservierung/Freigabe/Entnahme automatisiert geprüft.
- [x] Reservierter Bestand kann nicht ungewollt entnommen werden.
- [x] Historische Lagerbewertung automatisiert geprüft.
- [ ] Lageranfangsbestände je Produkt festlegen/importieren.
- [ ] Anfangsbewertung der Lagerbestände fachlich freigeben.
- [ ] Artikel-Ampel in Technikstückliste, Gesamtmaterialliste, eingebetteter Gesamtmaterialliste und Lieferantendialog in Odoo 19 praktisch prüfen; inklusive Produktwechsel, Gelb-Grenze und fehlendem Produktbezug.
- [ ] Ampel-Regelrevision bei Standardprodukt, Varianten, Mehrfachänderung, Rückänderung, Import/Upgrade und parallelen Transaktionen nachweisen; siehe `docs/PURCHASE_SIGNAL_RULE_REVISION_19.0.5.122.0.md`.
- [ ] Positionsrevision, übergeordnete Bestellfirma, UoM-Definitionen, implizite Berechnungen, Kopie/Import und gemeinsame Sperrreihenfolge prüfen; siehe `docs/PURCHASE_SIGNAL_LINE_REVISION_19.0.5.123.0.md`.
- [ ] Aktuelle Freigabeschlüssel mit kompatiblen und inkompatiblen Einheiten, exakter Gelbgrenze und Sperr-/Revisionsschutz bei UoM- und Firmenänderungen prüfen; siehe `docs/PURCHASE_SIGNAL_SCOPE_19.0.5.124.0.md`.
- [ ] Monotone Bestellrevision bei Firmenwechsel, Rückwechsel, Kopie, Mehrfachänderung und parallelen Transaktionen nachweisen; Revision in den Freigabeschlüssel übernehmen; siehe `docs/PURCHASE_SIGNAL_ORDER_REVISION_19.0.5.125.0.md`.
- [ ] Monotone Mengeneinheitenrevision, Rückänderung, Referenzhierarchie, Mehrfachänderung, Kopie, Upgrade und parallele Transaktionen nachweisen; beide vollständigen Revisionsketten im neuen Freigabeschlüssel sperren und prüfen; siehe `docs/PURCHASE_SIGNAL_UOM_REVISION_19.0.5.126.0.md`.
- [ ] Privates persistentes Ampel-Antragsmodell mit Pflichtbegründung, echten Rollen, unveränderlicher Entscheidung, Datenbank-Eindeutigkeit, Mehrfirmenzugriff und parallelen Transaktionen nachweisen; siehe `docs/PURCHASE_SIGNAL_REQUEST_19.0.5.129.0.md`.
- [ ] Geschützte V2-Entscheidungen für alle ausgewählten Bestellpositionen unter Sperre prüfen; fehlende, abgelehnte, veraltete oder widersprüchliche Entscheidungen und Kontextumgehung abweisen. Vollständige Bestellmitgliedschaft und Aktivierung aller Bestell-/Versandwege separat abnehmen; siehe `docs/PURCHASE_SIGNAL_BATCH_GUARD_19.0.5.133.0.md`.
- [ ] Gelbe Höchstmenge über alle Positionen derselben Produktvariante einer Bestellung in Referenzeinheit summieren; Grenzwert, gemischte Verpackungen, nachträgliche Positionsänderungen und revisionsgebundene Gruppenfreigabe in Odoo nachweisen. Isolierte Summenregel: `docs/PURCHASE_SIGNAL_AGGREGATE_19.0.5.134.0.md`.
- [ ] Vollständige Bestellpositionsabfrage mit Kopf-/Positionssperren, exakter rationaler Mengenumrechnung, Notizzeilen, Mehrbestellungen, Rechten und konkurrierenden Inserts/Deletes prüfen; Mitgliedschaftsrevision vor Aktivierung zwingend. Siehe `docs/PURCHASE_SIGNAL_ORDER_MEMBERSHIP_19.0.5.136.0.md`.
- [ ] Monotone Bestellmitgliedschaftsrevision bei Anlegen, Löschen, Verschieben, Rückänderung, Textwechsel, X2many-Kommandos, Kopie, Mehrfirmenrechten und konkurrierenden Transaktionen nachweisen; implizite Schreibpfade prüfen. Siehe `docs/PURCHASE_SIGNAL_MEMBERSHIP_REVISION_19.0.5.137.0.md`.
- [ ] Kanonischen Gruppenschlüssel unter echter vollständiger Bestellsperre prüfen: geänderte Mengenverteilung bei identischer Summe, Hinzufügen/Entfernen/Rückänderung, Regel-, Firmen-, Positions- und Mengeneinheitenrevision, Ablehnung von V2-Einzelentscheidungen als Gruppenfreigabe. Siehe `docs/PURCHASE_SIGNAL_GROUP_KEY_19.0.5.135.0.md`.
- [ ] Gesperrten Gruppenresolver mit echter Mitgliedschaftsrevision, Wiederherstellung, Mengenumverteilung, Notizzeilen und konsistentem Gruppensnapshot nachweisen; siehe `docs/PURCHASE_SIGNAL_LOCKED_GROUP_KEYS_19.0.5.138.0.md`.
- [ ] Antragsdialog und Entscheidungsliste mit echten Einkäufer-/Leitungsrollen, aktiven Firmen, fremden Anträgen, falscher Bestellzuordnung, unveränderlichen Snapshots und Browserbedienung prüfen; siehe `docs/PURCHASE_SIGNAL_UI_19.0.5.130.0.md`.
- [ ] Rollen-/firmenbezogene Benachrichtigung, fehlende Empfänger, Queue ohne Duplikate, reale E-Mail-Konfiguration und Zustellung in abgeschotteter Testumgebung prüfen; siehe `docs/PURCHASE_SIGNAL_NOTIFICATION_19.0.5.131.0.md`.
- [ ] Separate serverseitige Gelb-/Rot-Freigabe mit Rollen, Pflichtbegründung, unveränderlicher Entscheidung und Sperre aller Bestell-/Versandwege nachweisen; siehe `docs/MATERIAL_SIGNAL_VISIBILITY_19.0.5.120.0.md`.
- [ ] Bestellfreigabe mit reiner Freigeberrolle in echter Odoo-Datenbank prüfen: Kontextmanipulation, Ziel-/Quellbestellung, Standardfreigabe und bedarfsbezogene Bestellsnapshots; siehe `docs/PURCHASE_APPROVER_SCOPE_19.0.5.121.0.md`.
- [ ] Freigabeschlüssel v2 mit Bestellrevision und beiden vollständigen Mengeneinheitenketten, Altformat-Ablehnung, Rückänderungen sowie gemeinsamer Sperrung und Cache-Aktualisierung in Odoo 19 nachweisen; siehe `docs/PURCHASE_SIGNAL_KEY_V2_19.0.5.127.0.md`.
- [ ] Gesperrten Geltungsbereichsresolver mit echten konkurrierenden PostgreSQL-Transaktionen, NOWAIT/Retry, vollständiger Bestellmitgliedschaft, impliziten Änderungen und späterer Entscheidungssperre nachweisen; siehe `docs/PURCHASE_SIGNAL_LOCKING_19.0.5.128.0.md`.
- [ ] Mindestbestandsauffüllung für mehrere Anforderungen desselben Produkts mit einem Odoo-19-Integrationstest auf mögliche doppelte Auffüllung prüfen; siehe `docs/BUILD_STATUS.md` (Codeprüfung 21.11.2026).

## F. Mitarbeiterverwaltung, Fertigung und Mitarbeiteroberfläche

- [x] Eigene SAB-P Mitarbeiterverwaltung technisch angelegt.
- [x] Mitarbeiterstammdaten enthalten Name, Login, E-Mail, Aktivstatus und verknüpften Odoo-Benutzer.
- [x] Arbeitsbereiche als eigene Stammdaten angelegt, u. a. Mechanische Fertigung, Mechanischer Aufbau, Elektrische Verdrahtung, Prüfung, Endkontrolle und Service/Montage.
- [x] Mitarbeiter können einem oder mehreren Arbeitsbereichen zugeordnet werden.
- [x] Rollenfelder für Mitarbeiter-App, Projektleiter und Kundenfreigaben vorhanden.
- [x] Odoo-Zugang kann aus dem SAB-P Mitarbeiterdatensatz angelegt, aktualisiert, eingeladen, deaktiviert und reaktiviert werden.
- [x] Fertigungsschritte sind mit Arbeitsbereichen verknüpft.
- [x] Auswahl/Übernahme eines Mitarbeiters wird auf passende Arbeitsbereiche geprüft.
- [x] Mitarbeiter-App zeigt Mitarbeiter und Arbeitsbereich am Fertigungsschritt.
- [x] Freie Arbeit ist serverseitig auf passende Arbeitsbereiche begrenzt.
- [x] Normaler interner Benutzer erhält keine Mitarbeiter-/Fertigungs-App-Rechte.
- [x] SAB-P Mitarbeiter erhält nur notwendige Rechte; Projektleitung erhält Vollzugriff.
- [x] Mitarbeiter kann nur das eigene Mitarbeiterprofil lesen; Projektleitung kann alle verwalten.
- [x] Mitarbeiter kann Zeitbuchungen und Rückmeldungen nicht unter fremdem Benutzer anlegen/umschreiben.
- [x] Rückmeldungen können nur durch Projektleitung intern auf `Bearbeitet` gesetzt werden.
- [x] Ein normaler SAB-P Mitarbeiter kann einen zulässigen Fertigungsschritt starten/fertigmelden; der übergeordnete Fertigungsauftrag wird dabei kontrolliert systemseitig gestartet, ohne dem Mitarbeiter allgemeine Schreibrechte auf Fertigungsaufträge zu geben.
- [x] Automatisierter Migrationstest erhält alte Benutzerzuordnung und ergänzt vorhandenes Mitarbeiterprofil/Arbeitsbereich.
- [x] Odoo-19 `end-migrate.py` für bestehende Fertigungsschritte vorhanden.
- [ ] Reale Mitarbeiter mit Namen/Login/E-Mail anlegen.
- [ ] Reale Arbeitsbereiche je Mitarbeiter zuweisen.
- [ ] Reale Rechteverteilung je Mitarbeiter festlegen.
- [ ] Erstzugang/Passwort bzw. Einladung je realem Benutzer praktisch durchführen.
- [x] Record Rules: Mitarbeiter sieht nur eigene oder passende freie Arbeit.
- [x] Übernehmen automatisiert geprüft.
- [x] Start automatisiert geprüft.
- [x] Pause/Fortsetzen automatisiert geprüft.
- [x] Fertigmeldung automatisiert geprüft.
- [x] Zeitbuchung automatisiert geprüft.
- [x] Fahrtzeit ist als Tätigkeitsart vorhanden.
- [x] Foto-/Rückmeldung technisch geprüft.
- [x] Materialbedarfsmeldung technisch geprüft.
- [x] Gebuchte Zeiten sind geschützt.
- [x] Abgeschlossene Fertigungsaufträge sind geschützt.
- [ ] Smartphone- und Tabletansicht praktisch testen.

## G. Dokumente

- [ ] Dokumentarten fachlich vollständig bestätigen.
- [ ] Pflichtdokumente je Projektstatus festlegen.
- [x] Interne Dokumentfreigabe technisch geprüft.
- [x] Revision erzeugt neuen Stand und erhält Historie.
- [x] Überholte/freigegebene Stände sind geschützt.
- [x] Kundenfreigabe nur mit eigener Berechtigungsgruppe möglich.
- [x] Änderung von Kundentitel/-hinweis zieht Freigabe zurück.

## H. Kundenportal

- [ ] Portalzugang für realen Testkunde A anlegen.
- [ ] Portalzugang für realen Testkunde B anlegen.
- [x] Automatisierter Kunde-A/Kunde-B-Datentrennungstest vorhanden.
- [x] Fremde Projekt-/Dokument-/Fotozugriffe werden serverseitig geprüft.
- [x] Nur freigegebener Kundenstatus wird bereitgestellt.
- [x] Nur freigegebene Dokumente werden bereitgestellt.
- [x] Nur intern bearbeitete und freigegebene Fotos werden bereitgestellt.
- [x] Interne Kalkulations-/EK-/Margendaten werden vom Portal nicht bereitgestellt.
- [ ] Browser-/Smartphone-/Tabletansicht praktisch mit zwei realen Portalkonten testen.

## I. Nachkalkulation / Reporting

- [x] Ist-Stunden aus bestätigten Zeitbuchungen technisch geprüft.
- [x] Ist-Lohnkosten technisch berechnet.
- [x] Materialentnahmen mit Lagerbewegungen verknüpft.
- [x] Historische Materialbewertung technisch geprüft.
- [x] Listen-, Pivot- und Diagrammansicht technisch vorhanden; UI-Vertragstest schützt zentrale Kennzahlen und View-Modi.
- [ ] Deckungsbeitrag mit realem Musterprojekt fachlich gegenprüfen.
- [ ] Management-Grenzwerte für positiv/kritisch/negativ fachlich festlegen.
- [ ] Listen-, Pivot- und Diagrammansicht praktisch prüfen.

## J. End-to-End-Praxistest

- [x] Automatisierter End-to-End-Prozess vorhanden; aktueller Test umfasst echten aktiven SAB-P Mitarbeiterzugang und Arbeitsbereiche.
- [x] Historischer Härtungsstand `19.0.5.35.0` im Odoo.sh-Build bestätigt.
- [ ] Aktuellen Stand `19.0.5.113.0` für `44eb6eb` mit realem Odoo.sh-Integrationstest bestätigt.
- [ ] Zusätzlich echtes oder vollständig realistisches SAB-P Projekt praktisch durchspielen.
- [ ] Angebot/Kalkulation gegen bekannte Altwerte prüfen.
- [ ] Einkauf/Lager mit realen Artikeln prüfen.
- [ ] Fertigung mobil praktisch rückmelden.
- [ ] Dokumente/Kundenstatus praktisch freigeben.
- [ ] Kundenportal aus realer Kundensicht prüfen.
- [ ] Nachkalkulation gegen reale Erwartungswerte prüfen.

## K. Merge / Go-live

- [ ] Handbuch nach praktischem UI-Test final gegen tatsächliche Bezeichnungen prüfen.
- [ ] Produktivbackup vorhanden.
- [ ] Verantwortliche für Rollback benannt.
- [x] Branch-Abnahme technisch dokumentiert in `docs/BRANCH_ABNAHME.md`.
- [x] Rollback-Referenz und Wiederherstellungsablauf dokumentiert in `docs/ROLLBACK_PLAN.md`; praktische Wiederherstellung bleibt offen.
- [ ] Vor Merge den jeweils aktuellen Entwicklungs-**Code**-Commit mit echtem grünem Odoo.sh-Build inklusive Upgrade und Testlog nachweisen.
- [ ] Erst danach Merge von `agent/leitfaden-gesamtstand` nach `main`.
- [ ] Produktivupgrade kontrolliert ausführen.
- [ ] Smoke-Test nach Upgrade: Projekt/A26-Nummer, Angebot, Mitarbeiterverwaltung, Mitarbeiter-App, Portal, Dokumentdownload.

- [ ] Gruppenfreigabe-Persistenz `19.0.5.139.0`: Odoo-Upgrade und Regressionstests für Mengenaufteilung, Revisionsrückänderung, Rollentrennung, Firmenzugriff, unveränderliches Audit und konkurrierende Entscheidungen. Keine operative Gruppenfreigabe vor Abnahme. Siehe `docs/PURCHASE_SIGNAL_GROUP_STORAGE_19.0.5.139.0.md`.

- [ ] Gruppenfreigabe-Oberfläche `19.0.5.140.0`: Odoo-Upgrade, Rollen-/Firmenabgrenzung, gruppierte Gesamtmenge, Altanträge, Mailwarteschlange und Browser-Abnahme prüfen. Bestell-/Versandsperre noch separat umzusetzen. Siehe `docs/PURCHASE_SIGNAL_GROUP_UI_19.0.5.140.0.md`.

- [ ] Gruppenfreigabeprüfung `19.0.5.141.0`: Odoo-Tests für vollständige Gruppen, aktuelle und veraltete Entscheidungen sowie Rollen/Firmen; operative Bestell-/Versandpfade und parallele Transaktionen gesondert absichern. Siehe `docs/PURCHASE_SIGNAL_GROUP_GUARD_19.0.5.141.0.md`.

- [ ] Bestellaktionen `19.0.5.142.0`: Odoo-Regressionen für Gelb-Mengenaufteilung, fehlende und veraltete Rot-Freigaben, erneute Prüfung bei finaler Bestellfreigabe, unveränderte Standardbestellungen und bestehende Rollen; direkte Status-/Kennzeichenänderungen, Versand und parallele Transaktionen noch separat absichern. Siehe `docs/PURCHASE_SIGNAL_CONFIRMATION_19.0.5.142.0.md`.

- [ ] Statusschutz `19.0.5.143.0`: Odoo-Regressionen für direkte create/write-Umgehungen einschließlich Kontextdefaults, gemischte Batches, native Bestätigungs-/Freigabe-/Stornoaktionen, reguläre Bestellungen, Kennzeichenschutz und konkurrierende Datenbanktransaktionen prüfen. Versand und Zuordnung von Materialpositionen zu unmarkierten Bestellungen bleiben offen. Siehe `docs/PURCHASE_STATE_GUARD_19.0.5.143.0.md`.

- [ ] Positionszuordnung `19.0.5.144.0`: Odoo-Upgrade und Regressionen für explizite create/write-Zuordnung, Kontextdefaults, gemischte Batches, SAB-P-zu-SAB-P, normale Bestellungen, X2many-Pfade, Rollen und konkurrierende Transaktionen prüfen; Versand und umfassende Linkintegrität bleiben offen. Siehe `docs/PURCHASE_LINE_ASSIGNMENT_GUARD_19.0.5.144.0.md`.

- [ ] Merge-Vorprüfung `19.0.5.145.0`: Odoo-Regressionen für versendete RFQs, unveränderte Einzelbelege, Entwurfszusammenführung, Rollen, Firmen-/Währungs-/Lieferwegtrennung, Bedarfslinks und Paralleltransaktionen prüfen. Kein Wiederöffnen stornierter RFQs; Versand bleibt separat offen. Siehe `docs/PURCHASE_MERGE_PREFLIGHT_19.0.5.145.0.md`.

- [ ] Versandvorprüfung `19.0.5.146.0`: native RFQ-Aktion, Druckaktion, Composer-Zielauflösung, erneute Prüfung nach Dialogöffnung, Gelb/Rot und aktuelle Entscheidungen, interne Kommunikation, Standardbestellungen und Historie, alternative Reports, Mailwarteschlange und Paralleltransaktionen praktisch testen. Keine vollständige SMTP-/PDF-Sperre nachgewiesen. Siehe `docs/PURCHASE_DISPATCH_GUARD_19.0.5.146.0.md`.

- [ ] Report-Versandgrenze `19.0.5.147.0`: PDF/HTML/Text vor Renderer/Cache prüfen; echte HTTP-Download- und Direktpfade, Primär-/Replica-Routing, Rollen, reguläre und historische Bestellungen, gültige und veraltete Freigaben, Portale und parallele Transaktionen abnehmen. Mailwarteschlange und bereits erzeugte Anlagen weiterhin offen. Siehe `docs/PURCHASE_REPORT_DISPATCH_19.0.5.147.0.md`.
- [ ] Report-Regression `19.0.5.148.0`: roten Community-Ausgangslauf durch korrekt getrennte Composer-Phasen beheben; beide nativen Reportnamen in PDF/HTML/Text blockieren, normale und historische Bestellungen im Guard unverändert lassen. Neuen Community-Lauf und Odoo.sh gesondert nachweisen; siehe `docs/PURCHASE_REPORT_REGRESSION_19.0.5.148.0.md`.

- [ ] Versand-Signalstand `19.0.5.149.0`: vollständige gesperrte Bestellmitgliedschaft einschließlich Grün/Gelb unter Grenze, Headerrevisionen und unveränderte Freigabeschlüssel in Odoo nachweisen; Beleginhalt, Anlagenbytes, Empfänger, Queue-Persistenz, SMTP-Grenze und konkurrierende Transaktionen separat absichern. Siehe `docs/PURCHASE_DISPATCH_SIGNAL_DIGEST_19.0.5.149.0.md`.

- [ ] Gesperrter Versand-Snapshot `19.0.5.150.0`: beide Odoo-Regressionen (Grün-Mengenänderung/Rückänderung sowie leere/rote Bestellmitgliedschaft) nachweisen; gleichzeitige Datenbanktransaktionen, vollständigen Beleginhalt, Empfänger/Anlagen, Queue und SMTP separat absichern. Keine neue operative Versandfreigabe. Siehe `docs/PURCHASE_DISPATCH_LOCKED_SNAPSHOT_19.0.5.150.0.md`.

- [ ] Kaufmännischer Beleg-Fingerabdruck `19.0.5.151.0`: Odoo-Feldadapter, gesperrte vollständige Mitgliedschaft inklusive Textzeilen, referenzierte Stammdaten, Anlagenbytes, Empfänger, Queue-/SMTP-Grenze und Paralleltransaktionen nachweisen. Reiner Wertehash noch keine Freigabe oder Revisionszählung. Siehe `docs/PURCHASE_DISPATCH_DOCUMENT_19.0.5.151.0.md`.

- [ ] Versand-Belegadapter `19.0.5.152.0`: Odoo-Regressionen für Preis-/Text-/Kopfänderungen, leere und rote Bestellungen, unveränderte Gruppenschlüssel und native Feldtypen nachweisen; Steuerrelationen, Stammdaten, Berichtskontext, Empfänger/Anlagen, Paralleltransaktionen und Queue-/SMTP-Sperre separat absichern. Siehe `docs/PURCHASE_DISPATCH_ADAPTER_19.0.5.152.0.md`.

- [ ] Versand-Umschlag `19.0.5.153.0`: Odoo-Adapter für tatsächlich aufgelöste Empfänger/Absender, Anlagebytes, Mailvarianten und finale MIME-Serialisierung; geschützte Queue-Persistenz, aktuelle Freigabe am SMTP-Pfad, Retry/Teilversand/Altmail, parallele Transaktionen und Standardmail-Verhalten nachweisen. Reine Fingerabdrücke noch keine operative Versandsperre. Siehe `docs/PURCHASE_DISPATCH_ENVELOPE_19.0.5.153.0.md`.

- [ ] Native Mailvarianten `19.0.5.154.0`: tatsächlichen Aufruf vor Mutation der vorbereiteten Liste nachweisen, Benutzer-/Firmenbezug und Mail-/Anlagen-Sperren prüfen; native Partner-/CC-Varianten und Byteanlagen, URL-/Linkanlagen, Sonderheader, Absenderumschreibung, Queue-Splitting, Retry/Teilversand und SMTP-Bindung mit Odoo-Integrationstests ohne echte Mails abnehmen. Private Adaptermethode noch ohne operativen Aufruf. Siehe `docs/PURCHASE_DISPATCH_PREPARED_19.0.5.154.0.md`.

- [ ] Versandaufnahme-Persistenz `19.0.5.155.0`: Odoo-Upgrade, fehlende öffentliche ACL, create/write/unlink-Schutz, Benutzer-/Firmenbezug, gleichzeitige Einfügeversuche und Erhalt nach Mail-Auto-Delete nachweisen; vertrauenswürdige Lieferantenversand-Herkunft, Mail-/Anlagensperren, aktuelle PDF, Queue-Splitting, Retry/Teilversand und SMTP-Bindung separat abnehmen. Keine aktive Freigabe. Siehe `docs/PURCHASE_DISPATCH_BINDING_19.0.5.155.0.md`.

- [ ] Versandaufnahme ORM-/ACL `19.0.5.156.0`: fünf neue TransactionCase-Tests auf aktueller Community-Datenbank und Odoo.sh nachweisen, Upgrade separat prüfen; keine allgemeine ACL zur Warnungsunterdrückung vergeben. Positive private Capture-Integration, echte Auto-Delete-/SMTP-Pfade, Paralleltransaktionen und Lieferantenversand-Herkunft bleiben offen. Siehe `docs/PURCHASE_DISPATCH_BINDING_ORM_19.0.5.156.0.md`.

- [ ] Mindestbestandsplanung `19.0.5.158.0`: isolierte gemeinsame Auffüllmenge mit echten firmenscharfen Lager-/Zugangssnapshots verbinden, native und historische Zugänge deduplizieren, manuelle Mengen unverändert respektieren und vor Bestellung unter gemeinsamer Sperre neu berechnen. Echte Odoo-Tests für Teilwareneingang/Retoure und konkurrierende Bestellungen erforderlich. Siehe `docs/MINIMUM_STOCK_PLAN_19.0.5.158.0.md`.

- [ ] Native Zugänge und RFQ-Verpflichtungen getrennt prüfen (`19.0.5.159.0`/`19.0.5.160.0`): Übergang Entwurf → Bestellung → Teilwareneingang/Rückstand, Firmen/Lager/Produkt, echte Einheiten, historische Spiegel, direkte und mehrstufige Lieferwege, vollständige Sichtbarkeit, eindeutige Bedarfsbindung und Paralleltransaktionen. Keine RFQ-Reservierung. Siehe `docs/MINIMUM_STOCK_NATIVE_RFQS_19.0.5.160.0.md`.

- [ ] Lager-Geltungsbereich `19.0.5.162.0`: explizite Auswahl für neue ungebundene Bedarfe, Firmen-/Lagerwechsel, Vorgangsart, Einheiten, Historie, Record Rules und Paralleltransaktionen in Odoo nachweisen. Geschützte Persistenz und tatsächliche Reservierungs-/Bestellanbindung bleiben offen. Siehe `docs/MINIMUM_STOCK_REQUIREMENT_SCOPE_19.0.5.162.0.md`.

- [ ] Native Beschaffungsdeckung `19.0.5.164.0`: bestätigte und bedingte RFQ-Deckung in derselben gesperrten Odoo-Transaktion mit vollständigen Bruttofehlmengen und eindeutigen Kopf-/Positions-/Backorder-Identitäten prüfen; Entwürfe dürfen keine Reservierungen ändern. Persistente Lagerzuordnung und operative Aktivierung bleiben offen. Siehe `docs/MINIMUM_STOCK_COVERAGE_19.0.5.164.0.md`.

- [ ] Native Quant-Evidenz `19.0.5.165.0`: echte ORM-Tests zu Lager-/Firmenabgrenzung, Fremdeigentum, negativen Quants, Los-/Paketbeständen, archivierten Orten, Zugriffsrechten und Zuordnung nativer Reservierungen zu SAB-P-Bedarfen; keine Doppelverrechnung, vollständige gesperrte Momentaufnahme vor operativer Aktivierung. Siehe `docs/MINIMUM_STOCK_NATIVE_QUANTS_19.0.5.165.0.md`.

- [ ] Native Reservierungszuordnung `19.0.5.166.0`: echte ORM-Tests zu Quant-/Move-Line-Abgleich, Los-/Quellpaket, Teilreservierung, Entreservierung, Fremdeigentum, Bedarfsbindung, Record Rules und Paralleltransaktionen; Ledger-Überlappung separat nachweisen. Siehe `docs/MINIMUM_STOCK_RESERVATION_MATCH_19.0.5.166.0.md`.

- [ ] Reservierungszyklus `19.0.5.167.0`: echte Odoo-Regression in `TestSabStandardPurchaseBridge.test_native_quant_reservation_assignment_and_release` für physischen Wareneingang, Teilreservierung, Freigabe und erneute Zuteilung bei unverändertem historischem SAB-P-Ledger im Community-CI und Odoo.sh nachweisen. Test arbeitet mit privilegierten Testfixtures; Einkaufsrollen, Los-/Paketfälle, Mehrlager, echte Paralleltransaktionen und geschützte persistente Lagerzuordnung separat nachweisen. Siehe `docs/MINIMUM_STOCK_RESERVATION_CYCLE_19.0.5.167.0.md`.

- [ ] Reservierungszyklus-Korrektur `19.0.5.167.1`: den nach Odoo-19-Feldschema korrigierten Test vollständig erneut ausführen. Fehler in 167.0: `Invalid field 'name' in 'stock.move'`; keine Sollprüfung entfernen. Neuer Community- und Odoo.sh-Nachweis erforderlich. Siehe [Testfixture-Korrektur](MINIMUM_STOCK_RESERVATION_CYCLE_FIX_19.0.5.167.1.md).

- [ ] Lagerplanungsnachweis `19.0.5.168.0`: Odoo-Registry/Upgrade, private Erfassung, Rollentrennung, Manipulations-/Duplikatschutz und unveränderte Geschäftsdaten prüfen. Vor Aktivierung Änderungsrevisionen, gesperrte Aktualitätsprüfung, Historienabgleich und parallele Transaktionen nachweisen. Siehe [Lagerplanungsnachweis](MINIMUM_STOCK_SCOPE_BINDING_19.0.5.168.0.md).

- [ ] Lagerplanungsrevision `19.0.5.169.0`: echte Odoo-Regression für Lagerwechsel/Rückwechsel, unveränderte Erstzuordnung, Pflichtbegründung, veraltete erwartete Revision und direkten Manipulationsschutz; Upgrade, Mehrfirmenrollen und konkurrierende Inserts separat prüfen. Keine operative Bestell-/Reservierungsanbindung. Siehe [Lagerplanungsrevision](MINIMUM_STOCK_SCOPE_REVISION_19.0.5.169.0.md).

- [ ] Lagerplanungs-Aktualität `19.0.5.170.0`: Odoo-Regression für fehlende Zuordnung, Erstnachweis, aktuelle/veraltete Revision, Lagerwechsel/Rückwechsel und Ablehnung nach Bestellerzeugung; Einkaufsrollen, geänderte Produkt-/Mengendaten, Mehrfirmen, vollständige Historie und gemeinsame Transaktionssperren separat prüfen. Keine operative Aktivierung. Siehe [Aktualitätsprüfung](MINIMUM_STOCK_SCOPE_CURRENT_19.0.5.170.0.md).

- [ ] Transaktionssperre `19.0.5.171.0`: Odoo-Registry/Upgrade, private Sperrtabelle, UPSERT, zwei unabhängige PostgreSQL-Transaktionen (Erstinsert, bestehende Zeile, Rollback, Retry, unterschiedliche Firmen/Produkte, lagerübergreifender Wechsel), vollständige serverseitige Schlüssel und gemeinsame Sperrordnung der beteiligten Schreibwege nachweisen. Keine operative Aktivierung. Siehe [Transaktionssperre](MINIMUM_STOCK_TRANSACTION_GATE_19.0.5.171.0.md).

- [ ] PostgreSQL-Parallelprüfung (CI-Paket 10.12.2026, Modulversion 19.0.5.171.0): fünf neue Szenarien im tatsächlichen Community-CI-Protokoll postgres-gate.log erfolgreich nachweisen; keine Produktivdaten. Odoo-Request-Retry, Deadlocks, alle beteiligten Schreibpfade, tatsächliche Bestellerzeugung und Odoo.sh separat prüfen. Siehe [Parallelprüfung](MINIMUM_STOCK_TRANSACTION_GATE_POSTGRES_CI_2026-12-10.md).

## 10.12.2026 – Gemeinsame physische Fehlmengendiagnose (19.0.5.172.0)

- [x] Acht isolierte Rechen-/Adaptertests; gemeinsamer freier Bestand wird nur einmal berücksichtigt.
- [x] PostgreSQL-Parallelprüfung des Ausgangs-SHA `0c83639b`: fünf Tests erfolgreich; Community 230 Tests ohne Fehler.
- [ ] Echte Odoo-Regression der neuen Adapterkette mit vollständigen Bedarfen und unbeteiligten Reservierungen.
- [ ] Historische Lagerzuordnung, vollständige Sicht, gemeinsame Transaktionsgrenze, Zuordnung des freien Pools und Einkaufsdeckung vor operativer Aktivierung nachweisen.
- [ ] Odoo.sh zum neuen SHA separat verifizieren. [Paketnachweis](MINIMUM_STOCK_PHYSICAL_DEFICIT_19.0.5.172.0.md).

## 10.12.2026 – Serverseitiger Bedarfsumfang (19.0.5.173.0)

- [x] Sechs isolierte Tests mit ORM-Doubles; Syntaxprüfung.
- [ ] Echte ORM-Tests zu verpflichtenden/offenen/bestellten Bedarfen, unterschiedlichen Lagern, fehlenden/veralteten Nachweisen, Record Rules, Mehrfirmen und unverändertem Ledger.
- [ ] Vollständigkeit von Lager-, Bestell- und Historienevidenz, Behandlung gebundener Bedarfe und gemeinsame Transaktionsgrenze vor operativer Verwendung nachweisen.
- [ ] Odoo.sh separat nachweisen. [Paketnachweis](MINIMUM_STOCK_DEMAND_SET_19.0.5.173.0.md).

## 10.12.2026 – Gemeinsame Deckungsdiagnose (19.0.5.174.0)

- [x] Acht isolierte Rechen-/Adaptertests und Syntaxprüfung der neuen Python-Dateien.
- [ ] Echte ORM-Kette mit offenen und bereits bestellten Bedarfen, Teilzugängen, Backorders, Retouren, RFQs, Record Rules und vollständiger Historie nachweisen.
- [ ] Projektgebundene Überschüsse, Mindestbestand je Lager/Variante und gemeinsame Transaktionsgrenze vor operativer Verwendung klären; keine automatische Umlenkung oder Auffüllung.
- [ ] Odoo.sh separat nachweisen. [Paketnachweis](MINIMUM_STOCK_POOLED_COVERAGE_19.0.5.174.0.md).

## 10.12.2026 – Historischer Bestellpositionsabgleich (19.0.5.175.0)

- [x] Zehn isolierte Tests und Syntaxprüfung; bestätigte Zugänge, Rückgaben, stornierte Rückstände und offene Ersatzbewegungen getrennt.
- [ ] Vollständige ORM-Evidenz, tatsächliche Mengeneinheiten, Retourenverknüpfungen und Abweichungen zur kaufmännischen Empfangsmenge prüfen; echte Odoo-Regression.
- [ ] Gelieferte, noch nicht kommissionierte Bedarfe, Ledger-Spiegel, Reservierungsabgleich und Transaktionsschutz vor operativer Aktivierung einbinden.
- [ ] Odoo.sh separat nachweisen. [Paketnachweis](MINIMUM_STOCK_BOUND_RECEIPT_HISTORY_19.0.5.175.0.md).

## 10.12.2026 – Operative Lageranbindung mit Verpackungseinheiten (19.0.5.176.0)

- [x] Sechs echte Odoo-Regressionen gegen unveränderte Version 175 reproduzieren den Fehler: 6 Failures, 0 Errors.
- [x] Korrigierter Stand: 28 gezielte Odoo-Tests einschließlich aller sechs neuen Fälle ohne Fehler; Teilzugang, Backorder, Retouren, Kommissionierung, Bewertung und unveränderliche Angebots-/Technikreferenzen.
- [x] Syntax aller 335 Python-/139 XML-Dateien, 464 isolierte Python-Tests und 65 JavaScript-Prüfungen erfolgreich.
- [x] Vollständige aktuelle Community-Auswahl lokal: 239 Tests in 23 Klassen, 0 Failures, 0 Errors; alle 239 erwarteten Methodenstarts durch separaten Logprüfer bestätigt, beide Exitcodes 0.
- [x] Beide GitHub-Läufe der veröffentlichten SHA `e568fba2b9a6189dfa2d5cd24c2b919acf111938` erfolgreich; Nachweise in `BUILD_STATUS.md`.
- [x] Odoo.sh-Build 43715512 ausdrücklich SHA `e568fba2b9a6189dfa2d5cd24c2b919acf111938` zugeordnet: 524 Tests, 0 Failures, 0 Errors; Oberfläche Warning, Warnungen separat dokumentiert.
- [ ] Sichtbare Lagerbedienung der Version 176 mit getrennten Benutzern praktisch abnehmen; der technische Buildnachweis ersetzt diese Prüfung nicht.
- [ ] Vorhandene historische Pack-/Rollenbuchungen und native Bestände nachvollziehbar abstimmen; keine automatische Reparatur durch dieses Paket.
- [ ] Gemeinsame Mindestbestandsauffüllung und Paralleltransaktionsschutz operativ integrieren.
- [x] Odoo.sh-Zugriff im ersten zeitgesteuerten Lauf ausdrücklich geprüft: dort nicht verfügbar, im interaktiven Chat erfolgreich. Keine Gleichsetzung der beiden Ausführungsumgebungen.

[Paketnachweis](STOCK_UOM_BRIDGE_19.0.5.176.0.md).

## 10.12.2026 – Nativer Bestellpositionsabgleich (19.0.5.177.0)

- [x] Privater lesender ORM-Adapter für direkte Einstufen-Wareneingänge, tatsächliche Mengen, Rückgaben mit und ohne Bestellpositionslink, stornierte Rückstände und offene Ersatzbewegungen.
- [x] 25 isolierte Adapterprüfungen, 489 isolierte Python-Tests insgesamt; Syntax von 338 Python-/139 XML-Dateien und 130 Manifest-Datenverweise geprüft.
- [x] Neun echte Odoo-Regressionen mit nativen Bestellungen, Teilzugang, Rückständen, Retouren, Verpackungseinheiten, Benutzerrechten und unveränderten Geschäftsdaten.
- [x] Vollständiges lokales Odoo-Upgrade: 248 Tests in 24 Klassen ohne Fehler, alle Methodenstarts nachgewiesen; installierte Version `19.0.5.177.0` lesend bestätigt.
- [x] Unvollständige Sichtbarkeit, kaufmännisch/physisch widersprüchliche Empfangsmengen, offene Retouren, Retourenketten, falsche Firma/Lager und datierter Buchhaltungskontext werden abgewiesen.
- [ ] GitHub-Läufe und neuer Odoo.sh-Build auf der veröffentlichten SHA separat nachweisen; technische Ergebnisse der Basis 176 gelten nicht automatisch für 177.
- [ ] Historienergebnis mit aktuellem Bestand, eindeutiger Bedarfs-/Reservierungszuordnung und unverändertem Ledger unter gemeinsamer Transaktionssperre verbinden.
- [ ] Kaufmännische Rundungsabweichungen, Rückgaben ohne Erstattungsanpassung und mehrstufige Routen vor einer weitergehenden Unterstützung ausdrücklich abstimmen; derzeit sichere Ablehnung.
- [ ] Operative gemeinsame Mindestbestandsauffüllung mit ausdrücklicher Benutzerentscheidung integrieren und an konkurrierenden Bestellungen nachweisen.

[Paketnachweis](MINIMUM_STOCK_BOUND_RECEIPT_ADAPTER_19.0.5.177.0.md).

## 10.12.2026 – Operative gemeinsame Mindestbestandsprüfung (Testpaket, Version 177)

- [x] Ausgangs-SHA `2c49eac021d03e95888c192134f48e311d367a2b`: tatsächliche GitHub-Logs, 248 Community-Tests, fünf PostgreSQL-Tests und 489 isolierte Python-Tests erfolgreich.
- [x] Syntax der neuen Test-/Logprüferdateien und sieben isolierte Klassifikationstests erfolgreich; Git-Blobs entsprechen lokal geprüften Dateien.
- [ ] Drei neue positive native RFQ-Tests sowie drei bereits vorhandene Auswahl-/Lieferantentests in verbindlicher Community-Auswahl nachweisen (neu 254 reguläre Zielmethoden).
- [ ] Zwei getrennte Solltests für doppelte Auffüllung in Sammel-RFQ und nacheinander erstellten RFQs ausführen. Bekannte Fehlermeldung `KNOWN_FAIL_20_INSTEAD_OF_15` ist keine erfolgreiche fachliche Abnahme.
- [ ] Operative Korrektur mit vollständigem Lager-/Firmenbezug, aktuellen nativen Zugängen/RFQs, expliziter Auffüllzuordnung und gemeinsamer Sperre. Nach Korrektur die zwei Solltests in reguläre verbindliche CI-Auswahl übernehmen.
- [ ] Aktuellen Odoo.sh-Build sowie Browser-/Rollenabnahme separat bestätigen.

[Prüfpaket](MINIMUM_STOCK_SHARED_OPERATIONAL_TESTS_2026-12-10.md).

## 10.12.2026 – Projektzuordnung mehrerer Bewegungen (19.0.5.177.1)

- [x] Ausgangs-SHA `516190512c1b4328bdfc77a0b5661c341632d3c6`: 254 reguläre Odoo- und 5 PostgreSQL-Tests erfolgreich, beide separaten Mindestbestands-Solltests in echtem Odoo fehlgeschlagen (20 statt 15).
- [x] Sechs isolierte Prüfungen des neuen Methodenfragments lokal erfolgreich.
- [ ] Zwei neue echte Odoo-Regressionen der Zuordnungsliste, vollständige Community-CI und Odoo.sh zum Patch nachweisen.
- [ ] Mindestbestandskorrektur, historische Abgrenzung und gemeinsame Transaktionsgrenze weiterhin offen.

[Paketnachweis](RECEIPT_ASSIGNMENT_MULTI_MOVE_19.0.5.177.1.md).

## 10.12.2026 – Firmenabgrenzung nativer Bestellvorschläge (19.0.5.177.2)

- [x] Ausgangs-SHA `ad1ddf4458c8ca708ac877e446a22cb887849ed3`: 256 reguläre Odoo-Tests und fünf PostgreSQL-Paralleltests erfolgreich; beide Mindestbestands-Solltests weiterhin fehlgeschlagen (20 statt 15).
- [x] Sechs isolierte Prüfungen des Firmenpreflights erfolgreich, Syntax der neuen Testdateien geprüft.
- [ ] Zwei neue native Regressionen (fremde aktive Firma, fremde Kontextvorgabe, gültige Bestellung) in der Community-CI und Odoo.sh nachweisen; praktische Prüfung mit reiner Einkaufsrolle.
- [ ] Vollständige lagerbezogene gemeinsame Bestellmengenlogik, native Historie und parallele Schreibpfade separat abnehmen. Keine automatische Aufteilung in Firmenbestellungen oder nachträgliche Änderung historischer Bestellungen.

[Paketnachweis](NATIVE_PURCHASE_COMPANY_SCOPE_19.0.5.177.2.md).

## 10.12.2026 – Native Bedarfsidentität (19.0.5.177.3)

- [x] Ausgangs-SHA c2d5a9024412762f6f4e0643ba0f6f147707fbab: 258 reguläre Odoo-Tests und fünf PostgreSQL-Paralleltests erfolgreich; beide Mindestbestands-Solltests 20 statt 15.
- [x] Elf isolierte Prüfungen des tatsächlichen Guards erfolgreich; fünf neue Prüfungen gegen die lokal rekonstruierte alte Fassung fehlgeschlagen.
- [ ] Zwei neue native Regressionen der verpflichtenden CI-Auswahl und Odoo.sh separat prüfen.
- [ ] Direkte nachträgliche Linkänderungen, konkurrierende Neuanlagen, vollständige Mindestbestands-/Historienintegration und GUI-Rollenabnahme separat nachweisen.

[Paketnachweis](NATIVE_PURCHASE_REQUIREMENT_IDENTITY_19.0.5.177.3.md).

## 10.12.2026 – Schreibschutz nativer Bedarfsidentität (19.0.5.177.4)

- [x] Ausgangs-SHA 33e98801dc192d635851f1d14b84e501179b4704: 513 isolierte Python-Tests, 260 reguläre Odoo-Tests, fünf PostgreSQL-Paralleltests erfolgreich. Beide separaten Mindestbestands-Solltests weiter 20 statt 15.
- [x] Elf isolierte Prüfungen des tatsächlichen Schreibguards: fünf Fehler auf Ausgangsstand, elf erfolgreiche Prüfungen auf Kandidat; Syntax des Guards und neuer Testmethoden geprüft.
- [ ] Zwei neue native Regressionen im Community-CI und Odoo.sh nachweisen. Praktische Rollenabnahme offen.
- [ ] Gemeinsame Mindestbestandsintegration, Paralleltransaktionen und künftige mehrfache Bedarfszuordnung einer aggregierten Lieferantenposition separat prüfen. Keine historischen Daten umschreiben.

[Paketnachweis](NATIVE_PURCHASE_REQUIREMENT_IMMUTABILITY_19.0.5.177.4.md).

## 10.12.2026 – Priorisierte Benutzerkorrekturen / Layout 19.0.5.178.0

- [x] Kandidaten-CSS in isoliertem Chromium-DOM mit 1600 und 720 px geprüft; neue Testdatei syntaktisch gültig.
- [ ] Aktuelle CI, Odoo.sh-Asset-Bundle und GUI in Projekt, Angebot, Bestellung, Wareneingang, Rechnung und weiteren Formularen einschließlich Mobilansicht prüfen; explizite Mail-/Dateifunktionen und Angebotspanel erhalten.
- [ ] Lieferantenpositionen zusammenfassen, vollständige interne Mehrfachallokation und Beleg-/Ampelprüfung.
- [ ] Rechnungserstellung aus Wareneingang ausschließen, Drei-Wege-Abgleich beibehalten.
- [ ] Wareneingangsabbruch reproduzieren, Restmengen-/Korrekturlogik und Rollen/Bestände nachweisen.
- [ ] Projekt-Lieferschein-Auswahl fertiger UVen, Teil-/Sammellieferungen und PDF, Doppelbuchungsschutz.

[Verbindliche Details](BENUTZERABNAHME_2026-12-10.md).

## 10.12.2026 – Automatische Restlieferung 19.0.5.178.1

- [x] Ausgangs-SHA e84c7938344aa765ead97c3ae8457635680bb468: Schnelltests 48530294839 und Community 48530294837 abgeschlossen/success.
- [x] Fünf isolierte Methodenkörperprüfungen: Scope, gemischte Recordsets und Kontextflag erfolgreich.
- [ ] Native Teil-/Restlieferung ohne Stornierung, inklusive Never-Vorgangsart, UoM, unveränderte Bestell-/Projektwerte und keine automatische Rechnung im neuen CI-/Odoo.sh-Lauf nachweisen.
- [ ] Gesamtübersicht, autorisierte Korrektur, Abbruchursache WH/IN/00035 und GUI-/Rollenabnahme separat nachweisen.


## 10.12.2026 – Nullmengen-Sperre 19.0.5.178.3

- [x] Ausgangs-SHA e4aa0c77494ac582c9adf4f1ced29e521e8aead7: beide GitHub-Workflows abgeschlossen/success.
- [x] Elf isolierte Kandidaten-Methodenkörperprüfungen erfolgreich; kein nativer Lauf.
- [ ] Neue native Nullmengen- und Rollenregressionen, neuer CI-Aufrufvertrag, Restlieferungsregression und Odoo.sh-/GUI-Abnahme nachweisen.
- [ ] P00130: historische Ursache, Wiederherstellung fehlender Restpickings und autorisierte Korrektur separat prüfen. Gemischte Entwurfs-Pickings, Übersicht, Überlieferungen weiterhin offen.
- [ ] Bearbeitbare Verteilermatrix mit Freigabe und Kostenvergleich; NTG-Zuschlagsregel und Preisbindung prüfen.

[Benutzerabnahme](BENUTZERABNAHME_2026-12-10.md).

## 10.12.2026 – Gezielte Restwareneingangswiederherstellung 19.0.5.178.4

- [ ] Native CI: explizite Wiederherstellung bei fehlenden Pickings, Rollen, echte Teil-/Restbuchung, Wiederholung und unveränderte Historie nachweisen.
- [ ] Tatsächliche parallele Wiederherstellungsversuche und native konkurrierende Lagerprozesse prüfen; GUI/Filter im aktuellen Odoo.sh-Build abnehmen.
- [ ] Retouren, mehrstufige Lagerwege, fehlende Bewegungen bei noch offenen Pickings und sichere Gegenbuchung gesondert prüfen; keine automatische historische Massenreparatur.

- [ ] Wareneingang 19.0.5.178.5: destruktive Sammelbefehle CLEAR/SET und Mehrfach-DELETE/UNLINK dürfen offene Bestellbewegungen nicht entfernen; einzelne Nullung, Mengenänderungen, normale Transfers und native Backorders müssen weiterhin funktionieren. Reale Community- und Odoo.sh-Abnahme der drei Artikel 4/1/2 → 2/0/1 → Rest 2/1/1 ohne Rechnung; Bestellaggregation aus sieben Bedarfen bleibt eigener Nachweis. Siehe `docs/BENUTZERABNAHME_2026-12-10.md`.

- [ ] 178.6: Native CI von 178.5 meldete drei Fehler (fehlendes Legacy-Feld, fehlender Name in synthetischer Bestellzeile). Kandidatenkorrektur und zehn isolierte Guard-Prüfungen erledigt. Alle nativen Restlieferungs- und Rechnungsassertionen erneut erfolgreich nachweisen; siehe Benutzerabnahme. Odoo.sh und GUI offen.

- [x] 178.6: reguläre Community-Integration 270 Tests fehlerfrei, beide GitHub-Workflows success; getrennte Mindestbestands-Solltests weiterhin 20 statt 15.
- [ ] 178.7: bestellpositionsbezogene Übersicht, Filter, Berechtigungen und tatsächliche GUI prüfen; physische Retouren, Aggregation und neue Liefermengen bleiben offen. Siehe Benutzerabnahme.

- [x] 178.7: reguläre Community-Integration 271 Tests fehlerfrei; beide GitHub-Workflows success; getrennte Mindestbestands-Solltests weiterhin 20 statt 15.
- [ ] 178.8: aus der Übersicht bei offenem Artikel korrekten aktuellen Eingang öffnen, nach Teilzugang neuen Rest statt Historie öffnen, bei fehlendem Eingang explizit wiederherstellen ohne Buchung; Rechte und vollständige Lieferungen sperren. Native CI und GUI des Kandidaten nachweisen. Direkte Mengeneingabe in der Übersicht und Korrekturgegenbuchung bleiben offen.

## 10.12.2026 – Lieferanten-Bestellzeilentext 19.0.5.178.9

- [x] Ausgangs-SHA 12eaed5ea53f9ee591197c7807797f249f02491d: Schnelltests 48632666649, Community 48632666418 success; 273 reguläre native Tests, 5 PostgreSQL-Paralleltests erfolgreich. Zwei separate Mindestbestands-Solltests weiterhin rot (20 statt 15).
- [x] Isolierter Beschreibungsausschnitt: 3/3 nach Korrektur, 3/3 vor Korrektur fehlgeschlagen.
- [ ] Native CI des Kandidaten, Lieferanten-PDF und E-Mail ohne interne Zuordnungen einschließlich Bestellkopf prüfen; Lieferantenartikelnummern historischer Fehlerfälle und echte Bestellaggregation mit Mehrfachallokation separat offen.

## 10.12.2026 – Teilweise fehlender Wareneingang 19.0.5.178.10
- [x] 178.9: reguläre Community-Integration 273 Tests fehlerfrei; 566 isolierte Python-Tests (1 übersprungen); 5 PostgreSQL-Paralleltests; beide Workflows success. Zwei Mindestbestands-Solltests weiterhin rot (20 statt 15).
- [ ] 178.10: zwei Positionen, eine fehlende Bewegung bei noch offenem anderen Artikel; Berechtigungen, zeilenbezogene Buttons, exakte Wiederherstellung ohne Buchung/Rechnung, unveränderte offene und historische Mengen und erneute Ausführung prüfen. Native CI und GUI des Kandidaten noch nachweisen; Sonderfälle und Gegenbuchung bleiben offen.

## Rollenprüfung am finalen Buchungspunkt 19.0.5.178.11
- [x] 178.10: reguläre Community-Integration 274 Tests ohne Fehler, 570 isolierte Python-Tests (1 übersprungen), 5 PostgreSQL-Paralleltests; beide Workflows success. Separate Mindestbestands-Solltests weiterhin 20 statt 15.
- [ ] 178.11: Rollenprüfung am finalen Buchungspunkt, unveränderte Menge nach verweigerter Buchung, erlaubte Lagerbuchung ohne Rechnung, native CI und GUI nachweisen. Siehe Benutzerabnahme.

## 11.12.2026 – Geschäftskonditionen beim Zusammenführen 19.0.5.178.12

- [x] 178.11: beide GitHub-Workflows success, 275 reguläre native Tests ohne Fehler, 574 isolierte Python-Tests (1 übersprungen), 5 PostgreSQL-Paralleltests; beide gesonderten Mindestbestands-Solltests weiterhin 20 statt 15.
- [ ] 178.12: Bestellentwürfe mit unterschiedlichen Geschäftskonditionen getrennt halten, identische Konditionen weiter zusammenführen, native Tests und GUI nachweisen; Liefertermine, Preise, Einheiten, Lieferantenartikelnummern, echte Artikelaggregation und Mehrfachallokation separat offen.


## Lieferantenbeleg und Aggregationsdiagnose 19.0.5.178.13
- [x] 178.12: beide Workflows success, 277 native Tests ohne Fehler, 577 isolierte Python-Tests (1 übersprungen), 5 PostgreSQL-Paralleltests; Mindestbestandsdiagnose weiter rot.
- [ ] 178.13: Lieferantenbeleg ohne interne Zuordnungen, HTML-/PDF- und GUI-Nachweis; separate native 7→3-Diagnose explizit von regulärer CI unterscheiden. Kein Abnahmenachweis für Aggregation oder Mehrfachallokationen.

## QWeb-Einheitenanzeige 19.0.5.178.14
- [x] 178.13: Schnelltests success (583 Tests, 1 übersprungen); Community-Fehler im Lieferantenreport eindeutig reproduziert (0 Failures, 1 Error von 279 Tests). Nachgelagerte Diagnosen nicht erreicht.
- [ ] 178.14: nativen QWeb-Selection-Konverter, tatsächlichen Einheitentext und unveränderte Belegspalten/Zuordnungen in Community und Odoo.sh prüfen. Drei lokale Strukturtests ersetzen den Rendernachweis nicht. 7→3-Diagnose und Mindestbestand separat offen.


### Liefermengenerfassung 19.0.5.178.15

- [x] Dialog, native Buchungsanbindung und isolierte Mengenregressionen implementiert.
- [ ] Native CI: Teil-/Restlieferung einschließlich Projektzuordnung, Rechte, Null/Überlieferung und veralteter Dialog; GUI und Odoo.sh für exakt diesen Commit abnehmen.
- [ ] Korrekturgegenbuchung, bestätigte Überlieferung, echte parallele Buchung und Aggregation gesondert nachweisen.

### Liefermengenerfassung 19.0.5.178.16
- [x] 178.15: Schnelltests success; Community 0 Fehlerassertionen, 1 Laufzeitfehler von 282 Tests wegen ungültigem synthetischem Produktkopie-Testaufbau.
- [ ] 178.16: neue explizite Artikelanlage und unveränderte vollständige native Teil-/Restlieferungsprüfung, einschließlich Duplikat-/Rollenprüfung; CI, Odoo.sh und GUI belegen. Aggregation, Korrekturgegenbuchung und Mindestbestand weiterhin offen.


### Bestätigte Überlieferung 19.0.5.178.17
- [x] 178.16: beide GitHub-Workflows success; 282 native Tests fehlerfrei, 5 PostgreSQL-Paralleltests, 593 isolierte Python-Tests (1 übersprungen). Gesonderte Aggregations- und Mindestbestandsdiagnosen weiterhin rot.
- [x] Zeilenbezogene Überlieferungsbestätigung, unveränderte Bestellmengen als Nachbedingung, interne Notiz und 13 isolierte Mengentests.
- [ ] Native Überlieferung mit Restartikel und Projektallokation/Netto-EK, neue CI, Odoo.sh und GUI/Rollenabnahme; Korrekturgegenbuchung und Mehrfachallokation weiterhin offen. Native Standardmaske nicht geändert.


### Serverseitige Überlieferungsbestätigung 19.0.5.178.18
- [x] 178.17: beide GitHub-Workflows success, 284 reguläre native Tests ohne Fehler, 5 PostgreSQL-Paralleltests; 599 Python-Tests (1 übersprungen). Gesonderte Aggregations- und Mindestbestandsdiagnosen weiterhin rot.
- [ ] 178.18: ORM-Mengenänderung muss alte Überlieferungsbestätigung zurücksetzen; neue ausdrückliche Bestätigung und native Teil-/Restbuchung ohne Rechnung nachweisen. GUI-/Rollenabnahme, Aggregation und Korrekturgegenbuchung offen. Siehe Benutzerabnahme.


### Restwareneingang nach Retoure 19.0.5.178.19
- [x] 178.18: beide GitHub-Workflows success; 284 native Tests ohne Fehler, 605 isolierte Tests (1 übersprungen). Gesonderte Diagnosen: Aggregation und Mindestbestand weiterhin rot.
- [ ] 178.19: native direkte Retoure mit 6→4→6 netto und Projektreservierung, keine Änderung alter Buchungen, kein zweiter Auftrag/keine Rechnung, Wiederholung abweisen; Odoo.sh und GUI/Rollenabnahme. Automatische Gegenbuchung und automatisches Wiederöffnen weiterhin offen.

- [ ] 178.20: 178.19 Schnelltests mit neun Laufzeitfehlern in alten isolierten Scope-Doubles; Testharness korrigiert, 24 lokale kombinierte Prüfungen bestanden; vollständige neue Schnelltests und native CI prüfen. Kein Produktionsmodell geändert.


- [ ] Punkte 9/12: tatsächliche Odoo-Listenansichten, Rollen, Suchfilter, lange Namen, Aktionen und horizontales Scrollen bei 19.0.5.178.21 prüfen.
- [ ] Punkte 10/11/13: direkte Freigabe, vollständige Wareneingangsbedienung, Pflicht-Materialverwendung, NTG-Revisionskette und verbindliche Abrechnung inkl. Teilrechnungen. Verbindliche Details [Benutzerabnahme](BENUTZERABNAHME_2026-12-10.md).

- [ ] Punkt 10 / 19.0.5.178.23: direkte Freigabe von draft/sent/to approve, reine Freigeberrolle, Bestätigungs-/Analytik-/Artikelampelprüfungen, keine doppelte Freigabe oder Lagerbewegung, Rollen/GUI und unveränderte RFQ-/Rechnung-/Versandpfade. [Nachweis](DIRECT_PURCHASE_APPROVAL_19.0.5.178.23.md). Die frühere separate Vorlage ist nicht mehr Bedienvoraussetzung.

## 19.0.5.178.24 – Freigabe-Leerprüfung und reversible Nullsetzung im Wareneingang
Tatsächlicher roter Community-Lauf 48767583834 (1 Fehler von 287 Tests: leere Direktfreigabe nicht gesperrt). Operative positive Artikelprüfung an beiden Übergängen, gesamte Vorprüfung vor Nebenwirkungen. Einzelnes Zurückstellen/Wiederherstellen im Liefermengendialog ohne Lageränderung; zurückgestellte Zeilen ausgegraut, serverseitig gegen positive Menge gesichert. Native Verfügbarkeitsaktion nur bei SAB-P-Eingängen ausblenden; native Retourenregel bereits auf done begrenzt. Sieben plus fünf isolierte lokale Prüfungen erfolgreich. Neue CI/Odoo.sh/GUI noch offen. [Nachweis](PURCHASE_APPROVAL_AND_RECEIPT_SKIP_19.0.5.178.24.md).


## 19.0.5.178.26 – dynamische Materialmatrix und direkter Einstieg
[Nachweis und offene Abnahme](MATERIAL_MATRIX_19.0.5.178.26.md). Auftrags-/Projektaktion, dynamische Schrankspalten, getrennte EK-Referenzen sowie vorhandene Bearbeitungs- und Freigabeaktionen angebunden. Direkte Zellenbearbeitung, vollständige Spalten, Bestellaggregation, native CI und GUI/Rollenabnahme bleiben offen.

## 19.0.5.178.27 – Material-EK je Verteiler und gesamt
[Nachweis und offene Abnahme](MATERIAL_MATRIX_COSTS_19.0.5.178.27.md). Operative Kostenübersicht in Auftrags-/Paketmatrix, verbindliche und optionale Kosten getrennt, individuelle bekannte Technikreferenzen und unbekannte Preise korrekt ausgewiesen. Native CI und GUI des Kandidaten, direkte Matrixbearbeitung, Bestellaggregation, NTG und Mindestbestand offen. Keine historische oder produktive Datenänderung.

## 19.0.5.178.28 – Beschaffungsspalten in der Materialmatrix
[Nachweis und offene Abnahme](MATERIAL_MATRIX_PROCUREMENT_19.0.5.178.28.md). Artikelnummer, Lieferant, Liefertermine mit Bestellreferenz, Fehlmenge und Bestellnummern in der vorhandenen Auftrags-/Paketmatrix aus echten Zuordnungen; keine Buchungs-/Mengenänderung oder Rechteerweiterung. 14 isolierte Prüfungen bestanden; native CI/GUI, direkte Zellenbearbeitung, Aggregation und NTG offen.


## 19.0.5.178.29 – Matrix-Scroll und Lieferantenauswahl-Regression
[Nachweis und offene Abnahme](MATRIX_SCROLL_AND_SUPPLIER_REGRESSION_19.0.5.178.29.md). Ausgangs-Community-CI 48820143730: 1 Fehler von 294 Tests (0 native Bestellungen statt 2 nach nicht abgeschlossenem Lieferantenauswahldialog). Test führt den vorhandenen Dialog vollständig aus, behält sämtliche Beschaffungsassertionen. Matrix markiert scrollbaren Bereich und hält Pos./Artikel auf Desktop sichtbar. Keine Bestellmengen-/Lageränderung. Native CI und GUI des Kandidaten offen.


## 19.0.5.178.30 – Excel-Export der Materialmatrix
[Nachweis und offene Abnahme](MATERIAL_MATRIX_EXPORT_19.0.5.178.30.md). Downloadaktion in Auftrags-/Projektmatrix und aktiver Einkaufs-Gesamtstückliste; echte XLSX mit dynamischen Spalten, Kosten-/Beschaffungsreferenzen, numerischen Mengen/gerundeten EK und Textschutz. Keine neue Mengenberechnung oder Buchung, keine Rechteerweiterung. Vier isolierte XLSX-Prüfungen bestanden; native CI, HTTP-/Rollen-/GUI-Abnahme und praktische Druckausgabe offen. Aggregation, direkte Zellenbearbeitung und NTG bleiben offen.

## 19.0.5.178.31 – direkte Bearbeitungseinstiege aus der Materialmatrix
[Nachweis und offene Abnahme](MATERIAL_MATRIX_DIRECT_EDIT_19.0.5.178.31.md). Technische Mengen verlinken auf die jeweiligen Originalpositionen, Ergänzung mit expliziter Verteilerauswahl, Einkauf-Artikel/Lieferant auf vorhandene Dialoge. Keine neue Mengen-/Buchungslogik, Inline-Editierung und GUI/CI offen. Ausgangs-CI erfolgreich, separate Aggregations- und Mindestbestandsproben weiter rot.

## Paket 19.0.5.178.32 – direkter Ergänzungsdialog in der Matrix

[Nachweis und offene Abnahme](MATERIAL_MATRIX_ZERO_CELL_19.0.5.178.32.md). Roter nativer Ausgangstest 48853499736: Reihenfolge der identischen Verteiler-IDs; stabile Auswahlreihenfolge hergestellt. Nullzelle eines aktuellen Artikels öffnet einen ausdrücklich zu speichernden technischen Ergänzungsdialog mit exakter Verteiler- und Produktidentität; keine fremden Preis-/LV-/Ursprungswerte übernommen. Lokale isolierte Aktions-/Renderer-/Node-Prüfungen erfolgreich. Native neue CI und GUI offen; keine Aussage über Bestellaggregation, Mindestbestand, NTG oder Revisionsabrechnung als gelöst.


### 12.12.2026 – 19.0.5.178.35: Operative native Mindestbestandsauffüllung (Teilumfang)

Gemeinsamer Auffüllrest beim nativen Bestellvorschlag im belegten direkten Ein-Lager-Fall ohne Lagerhistorie. Offene RFQs und vollständig offene direkte Zugänge berücksichtigt, manuelle Mengen unverändert. Bestehende Historie und mehrdeutige Lagerwege für automatische Auffüllung gesperrt. 10 isolierte Tests erfolgreich; native CI, Teilwareneingang/Retouren, volle Transaktionsabdeckung, GUI und Gesamtfreigabe offen. Details: [docs/MINIMUM_STOCK_NATIVE_ORDERING_19.0.5.178.35.md](MINIMUM_STOCK_NATIVE_ORDERING_19.0.5.178.35.md).


### 12.12.2026 – 19.0.5.178.36: Mindestbestand bei vollständig retournierter nativer Fremdbestellung

Ausgang 178.35: Community 304 Tests, PostgreSQL 5 Tests, beide separat ausgeführten Mindestbestandsproben PASS (15 statt 20); Aggregationsprobe weiterhin 7 statt 3. Ab 178.36 müssen die beiden zuvor erfolgreichen Mindestbestandsproben zwingend bestehen. Im unverändert leeren und geprüften direkten Lagerumfang wird ein vollständig retournierter, nicht SAB-P-bedarfgebundener nativer Einkauf nur bei tatsächlich offenen, vollständig abgeglichenen Ersatzbewegungen angerechnet. Kein positiver Nettobestand, keine SAB-P-Historie, keine Änderung alter Buchungen. 7 isolierte Kandidatenprüfungen erfolgreich; neue native Regression und CI-/Odoo.sh-/GUI-Abnahme offen. [Nachweis](MINIMUM_STOCK_FULL_RETURN_19.0.5.178.36.md).


### 12.12.2026 – 19.0.5.178.37: Vollständig projektreservierte native Teilzugänge

Ausgang 178.36: Community 305 reguläre Tests, PostgreSQL 5 Tests, beide verpflichtenden Mindestbestandsproben PASS, native Aggregationsprobe weiterhin 7 statt 3. Teilpaket: automatische gemeinsame Auffüllung berücksichtigt direkt gebuchte projektgebundene Teilzugänge nur bei exakt abgeglichenen nativen Bewegungen, SAB-P-Zugangsjournal, individuellen Reservierungen und vollständig projektreserviertem physischem Bestand. Normale Picking-Abschlüsse für konfigurierte Mindestbestandsartikel verwenden den bestehenden Firma/Produkt-Transaktionszaun. Keine Änderung historischer Bewegungen. Freier physischer Bestand, gebundene Retouren, Kommissionierung und nicht kooperierende Schreibpfade weiterhin offen. 5 isolierte lokale Abgleichprüfungen erfolgreich; neue native CI, GUI und Odoo.sh offen. [Nachweis](MINIMUM_STOCK_RESERVED_PARTIAL_RECEIPT_19.0.5.178.37.md).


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

### 13.12.2026 – 19.0.5.178.61: NTG-Ansicht und native Regression

Ausgang 178.60: Schnelltests 49048451395 success (904 Python-Prüfungen, 3 übersprungen; JavaScript erfolgreich). Community 49048451430 rot: 0 failures, 1 error von 340 Tests, fehlendes `parent.sab_purchase_ntg_review` im Testkontext der kombinierten Angebotsansicht. Die native NTG-Materialübernahme wurde gestartet, im Log kein Fehler dieser Methode. Testkontext ergänzt, vorhandene Spaltenregression bleibt aktiv; neue native Prüfung der zusammengeführten Ansichten für normale und technische Entwürfe. Ausgewählte NTG-Artikel, Produkt, Menge, LV und NTG-Kennzeichen sowie Name kopierter Verteiler sind entsprechend bestehender serverseitiger Sperre in der Kalkulation nicht direkt editierbar. Sechs lokale isolierte XML-Attribut-/Ausdrucksprüfungen erfolgreich (keine Odoo-Registry). Neue CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine neue Abrechnungsfreigabe oder Aggregation. [Nachweis](NATIVE_PURCHASE_NTG_VIEW_LOCK_19.0.5.178.61.md).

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


### 13.12.2026 – 19.0.5.178.73: Technischer Sammelaustausch aus Materialmatrix

Ausgang 178.72 (2fe02b051c6fc134ea5a80332415cb73694b2f9f): Schnelltests 49118096981 und native CI 49118096926 success; 970/973 Python (3 übersprungen), 75 JS, 344 native Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsproben erfolgreich. Separate Aggregation weiterhin 7 statt 3. Neue explizite Mehrfachauswahl mit Austauschdialog, aktuellem Preisvorschlag, Pflicht-EK/Grund, unveränderlichen Mengen/Zuordnungen und Angebotsbasis; alte Lieferanten-/Legacy-Identität wird entfernt. Sperre bei veralteter Auswahl, anderer Einheit und fehlender Rolle. Fünf isolierte Kandidatenprüfungen erfolgreich; neue native Regression, CI/Odoo.sh/GUI noch offen. [Nachweis](docs/NATIVE_MATRIX_TECHNICAL_REPLACE_19.0.5.178.73.md).


### 13.12.2026 – 19.0.5.178.74: Technische Sammelentfernung und EK-Vorschau

Ausgang 178.73 (dce65ac9a9444b5c4dd7bf502c336639d4b7f4fa): Schnelltests 49124440764 und Community 49124440778 success. Gelesene Logs: 975/978 Python (3 übersprungen), 75 JS, 345 native Odoo-Tests, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben. Separate native Aggregation unverändert 7 statt 3. Technische Sammelentfernung ausgewählter, noch bearbeitbarer Zuordnungen mit ausdrücklicher Bestätigung, Pflichtgrund, aktueller Ausgangsauswahl, normalen Löschrechten und bestehendem Audit je Verteiler. Gemeinsame EK-Vorschau für Austausch/Entfernung zeigt ausgewählte Mengen und vorher/nachher/Differenz, unbekannte Preise ausdrücklich statt Nullpreisannahme. Zwölf lokale isolierte Prüfungen des neuen Methodenkörpers erfolgreich; neue native Regression ergänzt, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung. [Nachweis](NATIVE_MATRIX_TECHNICAL_REMOVE_19.0.5.178.74.md).


### 13.12.2026 – 19.0.5.178.75: Einkaufs-Matrixzelle direkt und verbindlich je Verteiler bearbeiten

Ausgang 178.74 (4770bd31b6d78dc42835eb1e7216d78ffeecbb4f): Schnelltests 49130705535 und Community 49130705601 success; 987/990 Python, 75 JS, 346 native Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsproben. Native Aggregation weiterhin 7 statt 3. Neue direkte Einkaufs-Zellaktion öffnet bestehenden Änderungsdialog mit unveränderlichem Verteilerumfang, vollständigem Paket-Fingerprint und Kostenvergleich; kein zusätzlicher technischer Freigabeschritt. Native Regressionen erweitert, neue CI und GUI/Odoo.sh noch offen. [Nachweis](NATIVE_MATRIX_PURCHASE_CABINET_19.0.5.178.75.md).


### 13.12.2026 – 19.0.5.178.76: unbekannte EK in der Einkaufs-Matrixbearbeitung

Operative Korrektur der Schrank-/Positions-/Projektvorschau: fehlender EK bei positiver aktiver Menge wird nicht als Einsparung angezeigt; bekannte Teilbeträge bleiben sichtbar, davon abhängige Deltas sind nicht erfasst. Kompakte Beträge und Deltas im Einkaufsdialog bei unvollständigen Preisen ausgeblendet. Keine Änderung der Buchungslogik, historischen Referenzen oder Freigaben. Sechs lokale isolierte Prüfungen bestanden, neue native Regression ergänzt. Native Kandidaten- und GUI-Abnahme offen. Ausgang 178.75: native Community-Integration erfolgreich; gesonderte Aggregationsprobe weiterhin 7 statt 3. Details: [Paketnachweis](NATIVE_MATRIX_PURCHASE_UNKNOWN_EK_19.0.5.178.76.md).


### 13.12.2026 – 19.0.5.178.77: unabhängiger Wareneingangsabgleich auch bei gleicher Einheit

Ausgang 178.76 (`9eadb653c229a0b03e101a3fbaf4ff1969a70a2e`): GitHub-Schnelltests 49143155984 und Community 49143155976 success; 994/997 isolierte Python-Prüfungen (3 übersprungen), 347 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Die operative direkte Liefermengenerfassung prüft bei identischer Bestell- und Lagereinheit jetzt ebenfalls die tatsächlich abgeschlossenen zählenden Lagerbewegungen statt die gerundete Empfangsanzeige mit sich selbst abzugleichen. Falsche Artikel und nicht endliche/negative Bewegungsmengen werden abgewiesen. Neun lokale isolierte Methodenkörperprüfungen erfolgreich (Ausgang: neun fehlgeschlagene Assertions/Subtests). Native Regression mit echter Teil-/Restbuchung und Fehler-Injektion in den lesenden Bewegungsresolver erweitert; Kandidaten-CI, Odoo.sh und GUI offen. Keine historische oder produktive Datenänderung; keine operative Bestellaggregation. [Nachweis](NATIVE_RECEIPT_EXACT_HISTORY_19.0.5.178.77.md).


### 13.12.2026 – 19.0.5.178.81: Keine stille Lagerhistorienkorrektur bei Modulupgrade

Ausgang 178.80 (2c62d29fb69edf7dc04d71f7feffb5c179b1cd0a): Schnelltests 49168696404 und Community 49168697092 success; gelesene Logs 1025/1028 Python (3 übersprungen), 349 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Aggregation weiterhin 7 statt 3. Der tatsächlich vorhandene stock.move.init-Hook schrieb bei Registry-Initialisierung fehlende Zuordnungen aus dem heutigen Bestellbedarf ohne Status-/Firmengrenze nach. Dieser automatische Schreibpfad entfällt. Neue Bewegungen behalten ihre vorhandenen Vorbereitungs-/Split-Hooks; unklare Altdaten werden nicht automatisch repariert. Zwei isolierte lokale Methodenausschnitt-Prüfungen (Ausgangs-SQL und Kandidat ohne SQL) erfolgreich; echte synthetische Odoo-Regression für abgeschlossene und offene Restbewegung ergänzt, Kandidaten-CI noch offen. Keine historische oder produktive Datenänderung durch diesen Lauf. Siehe [Nachweis](STOCK_MOVE_UPGRADE_HISTORY_GUARD_19.0.5.178.81.md).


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


### 15.12.2026 – 19.0.5.178.127: ausgewählte native Teilrücknahmen
Basis `0530830e72fcd8071f5426e5b910734fc75f4493`: [Schnelltests 49619357042](https://github.com/spreyer-prog/sab-p/actions/runs/49619357042) und [Community 49619357093](https://github.com/spreyer-prog/sab-p/actions/runs/49619357093) completed/success, tatsächliche Jobprotokolle gelesen: 1314 Python-Prüfungen (6 übersprungen), 76 JavaScript-Prüfungen, 0 failed/0 errors bei 374 nativen Tests einschließlich Auslieferung/Vollrücknahme, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben PASS. Die separat ausgewiesene native Aggregationsdiagnose ist weiterhin KNOWN_FAIL_7_INSTEAD_OF_3; keine Gesamtabnahme.
Neuer Kandidat: Teilrücknahme aus gebuchtem Lieferschein mit Auswahl je ursprünglicher nativer Bewegung, ganzer positiver Stückzahl und erneut serverseitig geprüfter Restmenge. Eine offene Rücknahme je ursprünglichem Lieferschein; weitere Teilrücknahmen erst nach Buchung/Storno, schon gebuchte Mengen werden angerechnet. Native Gegenbuchung, Original bleibt unverändert. Die bisherige Vollrücknahme nimmt nur noch offene Restmengen zurück und öffnet bei Wiederholung den vorhandenen Beleg. Kein Lagerzugang durch Dialogerstellung. Freigabemengen werden erst bei tatsächlicher Gegenbuchung wieder verfügbar. Geschützte Dialogidentität, Rollen- und Firmenprüfung, bestehende Transaktionssperren, keine neue öffentliche ACL.
Lokale isolierte Prüfung des exakt abgelesenen Historienfunktionsrumpfs samt dispatch_quantity: 10/10 erfolgreich; Vergleich mit .126 reproduziert die Sperre einer gebuchten Teilrücknahme (0 verfügbar statt 1). Repository-Regressionen für Teilrücknahmen, Übermengen, Dubletten und getrennte Lieferungen ergänzt. Native synthetische E2E-Regressionsmethode erweitert: zwei tatsächlich gebuchte Lieferungen (UV1/UV3), ausgewählte Rücknahme von 1 UV1, erneuter veralteter Dialog, vollständiger Rest, Lagerbestand, Rollentrennung und fremde Bewegungsidentität. Kandidaten-CI noch offen; kein vollständiger lokaler Checkout oder Odoo-Laufzeit. GitHub-API erreichbar, direktes Git DNS fehlgeschlagen, Chromium tatsächlich gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; keine authentifizierte Sitzung, Build-ID oder Enterprise-Logs, GUI/PDF-Abnahme nicht erfolgt. Keine Produktivdaten, keine historischen Buchungen verändert, kein Merge/Force-Push. Bestellaggregation, Revisionsabrechnung, Matrix-Gesamtabnahme und produktionsnahe Abnahme bleiben offen. Serien-/Chargen- und Mehrstufenrouten sind weiterhin nicht freigegeben.


### 15.12.2026 – 19.0.5.178.128: Zugriffsschutz des Teilrücknahmedialogs
Die Schnelltests von .127 [49633395036](https://github.com/spreyer-prog/sab-p/actions/runs/49633395036) sind erfolgreich, native Integration [49633395141](https://github.com/spreyer-prog/sab-p/actions/runs/49633395141) beim Abruf laufend. Unabhängige Sicherheitsdurchsicht des neuen TransientModel: verknüpfte Lagerdaten dürfen nicht per compute_sudo aus frei vorgegebenen Bewegungs-IDs gelesen werden. Related-Felder ohne compute_sudo; Ursprungsbeleg beim direkten RPC-Create und vor der Ausführung mit Rolle, Firmen-, Beleg- und Buchungsprüfung; jede Dialogzeile beim Create/Write gegen tatsächlichen Ursprungsbeleg und Leserechte geprüft, Herkunft/Restmengensnapshot nach Anlage unveränderbar. Native Negativregression für direkte fremde Zeilenanlage und Umschreiben ergänzt; Kandidaten-CI separat nachweisen. Keine Produktivdaten, keine Historienänderung. 


### 15.12.2026 – 19.0.5.178.129: Lieferantenzuordnung mit direkter Material-EK-Prüfung
Ausgang `fec20e9c8bfb8488b7a21b03f5bbaa781201f0a6`: Schnelltests [49633725664](https://github.com/spreyer-prog/sab-p/actions/runs/49633725664) und Community [49633725666](https://github.com/spreyer-prog/sab-p/actions/runs/49633725666) abgeschlossen/success. Gelesenes Community-Log: 374 Tests ohne Fehler, beide Mindestbestandsproben PASS, separate Aggregationsprobe mit geprüftem Wareneingang/Rückgabe/Recovery/Rechnung weiterhin 7 statt 3 (KNOWN_FAIL). Neue Funktion: Beim bestehenden Lieferantenzuordnungsdialog für eine einzelne Materialgruppe wird nach Auswahl und ausdrücklicher Übernahme direkt der vorhandene kontrollierte Materialeditor mit allen exakten Zuordnungen, Lieferanten und Netto-EK geöffnet. Keine automatische Materialänderung, kein Bestellvorschlag; bestehender Materialeditor übernimmt erst nach ausdrücklicher Prüfung und erhält Angebots-/Technikreferenzen und Audit. Unveränderter Lieferant behält individuell festgelegten Preis einschließlich Null-EK. Master-only bleibt ausdrückliche Alternative, mehrere Gruppen bleiben einzeln zu prüfen. 6 lokale isolierte Prüfungen des neuen Planungsfunktionsrumpfs erfolgreich, zwei native Regressionen ergänzt; Kandidaten-CI und GUI/PDF offen. Direkter Git-DNS fehlgeschlagen, kein vollständiger lokaler Odoo-Checkout oder PostgreSQL; Chromium-Test ohne erfolgreichen Odoo.sh-Abruf, keine bestätigte authentifizierte Sitzung/Logs. Keine historische oder produktive Datenänderung. Keine native Bestellaggregation. Keine neue Automation.


### 15.12.2026 – 19.0.5.178.130: Mehrere Artikelgruppen direkt zur Material-EK-Prüfung
Ausgang `f6b3b68e9c42349a9448e8096f8ecfc53c63dcc3`: [Schnelltests 49645546777](https://github.com/spreyer-prog/sab-p/actions/runs/49645546777) und [Community 49645546811](https://github.com/spreyer-prog/sab-p/actions/runs/49645546811) completed/success. Gelesene Logs: 1322 Python-Prüfungen, 6 übersprungen; 376 native Odoo-Tests ohne Fehler, 2 Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Bei Mehrfachauswahl öffnet die vorhandene Lieferantenzuordnung jetzt eine dedizierte Liste der betroffenen Artikelgruppen mit direkter, vorausgefüllter Material-EK-Prüfung je Gruppe. Jede Gruppe wird separat und mit frischem Materialeditor geprüft; ausgewählte Lieferantenartikel und deren EK sowie exakte Gruppenpositionen/Status werden an den transienten Ausgangsdialog gebunden. Änderungen anderer Artikel am selben Paket dürfen die unveränderte Gruppe nicht pauschal sperren. Veränderte Gruppe, fremde Gruppe, veralteter Lieferant/EK werden abgewiesen. Keine automatische Projektmaterialänderung oder Bestellerzeugung; die bestehende Kosten-/Freigabe-/Auditlogik bleibt zuständig. Fünf lokale isolierte Prüfungen des neuen Gruppen-Fingerprint-/Auswahlpfads erfolgreich; zwei native Regressionen ergänzt. Kein vollständiger lokaler Odoo-Checkout oder PostgreSQL; Chromium gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, DNS für GitHub und Odoo.sh fehlgeschlagen, GitHub-API verfügbar. Kandidaten-CI und GUI/PDF offen. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. Projektbezogene Mehrfachaggregation und Revisionsabrechnung bleiben offen. Keine neue Automation.


### 16.12.2026 – 19.0.5.178.132: mehrfach enthaltenes identisches NTG-Material
Ausgang `cd4334ee952e05299e0d1cb5d8be77ef682a104c`: [Schnelltests 49667445682](https://github.com/spreyer-prog/sab-p/actions/runs/49667445682) und [Community 49667445722](https://github.com/spreyer-prog/sab-p/actions/runs/49667445722) completed/success. Gelesener nativer Job: 380 Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS, separate Aggregationsprobe weiterhin 7 statt 3. Operative Nachtragskalkulation akzeptiert mehrere proportionale Normalpositionen desselben exakten Artikels derselben Einheit; summierte Materialmenge je Kalkulationseinheit sichtbar, einzelne Snapshots und tatsächlicher Projekt-EK bleiben erhalten. Beispiel 6 Stück à 13 EUR, Kalkulationsartikel 1+2 Stück: 2 Kalkulationseinheiten, 78 EUR Material-EK. Andere Produkte, optionale/fixe Mengen und Hilfsmaterial benötigen gesonderte Klärung. Wiederholung desselben Artikeltreffers öffnet bestehende NTG-Zeile. Kundenbeauftragung dokumentierbar, keine automatische Abrechnung, kein Materialrückfluss oder zusätzliche Bestellung. Sieben isolierte lokale Mengenprüfungen erfolgreich; neue isolierte/native Regressionen ergänzt. Kandidaten-CI und GUI/PDF-/Enterprise-Abnahme offen. Kein direkter Git-/Odoo.sh-DNS, kein authentifizierter Browser/Build/Logs, kein lokales Odoo. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. [Paketnachweis](PURCHASE_NTG_REPEATED_COMPONENTS_19.0.5.178.132.md). Projektbezogene Mehrfachaggregation und Revisionsabrechnung bleiben offen.


### 16.12.2026 – 19.0.5.178.133: Mengeneinheiten vor Nachtragsabrechnung
Ausgang `40ecc70be6cf6165fb56e2e608a3d1e28a62d3d1`: [Schnelltests 49677893158](https://github.com/spreyer-prog/sab-p/actions/runs/49677893158) und [Community 49677893087](https://github.com/spreyer-prog/sab-p/actions/runs/49677893087) completed/success; tatsächliche Logs: 1345 Python-Tests einschließlich 6 übersprungen, 381 reguläre native Tests, fünf PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Operativer Rechnungsbuchungs-Guard bei offenen technischen NTG prüft gemeinsame UoM-Referenz, positive endliche Faktoren/Rundung und endliche Vertrags- und kumulierte Rechnungsmengen; keine dimensionsfremde Rechnung/Retoure als Teil- oder Schlussrechnung interpretieren. Kompatible Verpackungen und echte Teilrechnungen bleiben zulässig, fremde ungebuchte Entwürfe bleiben unberücksichtigt. 12 lokale isolierte Prüfungen der rekonstruierten Methodenrümpfe erfolgreich; Ausgang 5 Failures, 3 Errors. Bestehende native Buchungsregression mit synthetischem, zurückgerolltem inkompatiblem Rechnungsentwurf erweitert; Kandidaten-CI noch offen. Keine historische oder produktive Buchungsänderung. GitHub-API verfügbar, direktes Git und Odoo.sh-DNS fehlgeschlagen, isolierter Chromium-Start nach Zeitlimit ohne Seiteninhalt, keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs, keine lokale Odoo-Laufzeit. Kein Merge, kein Force-Push. Projektbezogene Mehrfachaggregation und verbindliche revisionsübergreifende Abrechnung bleiben offen; keine vollständige Abnahme.

### 16.12.2026 – 19.0.5.178.134: firmenbezogene native Lieferantenpreiszeilen
Ausgang `3ef10e2038e80fae32cb5f88f8495af265dc8c58`: [Schnelltests 49687389796](https://github.com/spreyer-prog/sab-p/actions/runs/49687389796) und [Community 49687389833](https://github.com/spreyer-prog/sab-p/actions/runs/49687389833) completed/success. Gelesene Logs: 1354 isolierte Python-Prüfungen einschließlich 6 übersprungen; 381 native Odoo-Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Operative Lieferantenpreissynchronisierung schützt fremde und globale native Preislistenzeilen vor Umwidmung in die aktive Firma. Bestehende eindeutige Firmenzeile wiederverwenden, sonst neue Zeile; ohne gültigen Firmenlink mehrdeutige Treffer nicht willkürlich auswählen. Sechs lokale isolierte Prüfungen am rekonstruierten Methodenkörper erfolgreich, Ausgang vier Failures. Native Regression für Firmenwechsel und tatsächliche RFQ-Erzeugung ergänzt; Kandidaten-CI offen. Kein direktes Git/Odoo.sh-DNS, kein authentifizierter Browser/Build/Logs und keine lokale Odoo-Laufzeit. Keine Migration oder historische Buchungsänderung. Die alte SAB-Verknüpfung bleibt ein zuletzt verwendeter Link, keine neue Firmenpreisdatenbank oder Währungsumrechnung. Projektbezogene Mehrfachaggregation und Revisionsabrechnung bleiben offen. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_SUPPLIERINFO_COMPANY_SCOPE_19.0.5.178.134.md).


### 16.12.2026 – 19.0.5.178.135: Lieferantenauswahl nach Firmenwechsel
Ausgang `7b0390e0fa892ee482e9a2ba13fca2dfc34ab861`: Schnelltests [49696399469](https://github.com/spreyer-prog/sab-p/actions/runs/49696399469) success; Community [49696399358](https://github.com/spreyer-prog/sab-p/actions/runs/49696399358) failure, gelesener Job 153082623790: 0 failed, 1 error(s) of 382 tests; KeyError 'domain' im Firmenwechsel-RFQ-Test. Die gemeinsame Lieferantenauswahl berücksichtigt bei zuletzt fremdem nativen Preiszeiger genau eine lesbare eigene Preiszeile mit exaktem Produkt, Kontakt und Lieferantencode. Kein fremder Preiszugriff, keine Umwidmung; unzulässige Firmen und mehrdeutige Treffer bleiben gesperrt. Acht lokale isolierte Kandidatentests erfolgreich, Ausgang zwei Failures, native Regression ergänzt und unverändert aktiv; neue CI/Odoo.sh/GUI noch offen. Direkter Git- und Odoo.sh-DNS gescheitert, Chromium ohne DOM, keine authentifizierte Sitzung oder Enterprise-Logs. Keine historische oder produktive Datenänderung. Projektaggregation und revisionsübergreifende Abrechnung offen. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/SUPPLIER_SELECTION_COMPANY_SCOPE_19.0.5.178.135.md).


### 16.12.2026 – CI-Korrektur zu 19.0.5.178.135 (nur Testbestand)
Ausgang `de85877230f60f7a8c6be0dd7fe49534013c9c2d`: [Schnelltests 49705600928](https://github.com/spreyer-prog/sab-p/actions/runs/49705600928) failure (Python-Job 153113317281: 1368 Tests, 8 Fehler, 6 übersprungen; Syntax und JavaScript erfolgreich). Acht vorhandene isolierte Lieferantenauswahltests scheitern an veralteten Testdoubles (`dict` ohne `env.companies`); die beiden produktiven Methodenkörper werden nun gemeinsam mit passenden Firmen-, Produkt-, Partner- und Lieferantenpreis-Testobjekten ausgeführt. Alle bisherigen Assertions bleiben erhalten; zusätzliche Negativprüfung für archivierte/fremde Produkte und unzulässige Firma. Lokale Reproduktion am rekonstruierten unveränderten Methodenkörper: vorher 8 Fehler, nachher 9/9 Tests erfolgreich, Testdatei syntaktisch gültig. [Community 49705600935](https://github.com/spreyer-prog/sab-p/actions/runs/49705600935) success: Job 153113316999, 382 reguläre Odoo-Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Separater nativer Aggregationstest weiterhin ausdrücklich `KNOWN_FAIL_7_INSTEAD_OF_3`. Modulversion unverändert, keine produktiven Methoden geändert, keine Tests deaktiviert. Kein vollständiger lokaler Checkout (Git-DNS), isolierter SHA-basierter Kandidat. Odoo.sh-DNS fehlgeschlagen, Chromium nach 12 s ohne DOM, keine authentifizierte Sitzung/Build-ID/Logs; keine lokale Odoo-/PostgreSQL-Laufzeit. Neuer CI-Nachweis noch offen. Kein Merge/Force-Push/Produktivzugriff. Nächster operativer Schwerpunkt: Mehrfachallokation im nativen Bestell-/Lager-/Projektstatus-Verbund; keine Aktivierung ohne Mengen- und Retourenregression.


### 16.12.2026 – 19.0.5.178.136: unveränderliche Bedarfsherkunft
Ausgang `1912b4e67957891c4f4461ac0e61f22763c3d6f9`, Schnelltests [49713179803](https://github.com/spreyer-prog/sab-p/actions/runs/49713179803) success (1369 Tests, 6 übersprungen). Falscher Stücklistenkopf bei Bedarfserzeugung wird abgewiesen; direkte Umbindung der Herkunft gesperrt. Native Bestellerzeugung/-freigabe/-versand und Matrix prüfen die Zuordnung; keine automatische historische Korrektur. Acht lokale isolierte Methodenkörperprüfungen erfolgreich (Ausgang 5 Failures/1 Error), zwei native Regressionen ergänzt; Kandidaten-CI/Odoo.sh/GUI noch offen. Direkter Git-DNS und Odoo.sh-Zugang fehlgeschlagen (Chromium ERR_BLOCKED_BY_ADMINISTRATOR). Aggregation 7→3 und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](REQUIREMENT_SOURCE_IDENTITY_19.0.5.178.136.md).

### 16.12.2026 – 19.0.5.178.137: Bedarfsherkunft im Projektfortschritt und CI-Korrektur
Ausgang `05234a406bdacad49ec6155a5995f23efe3dc72a`: [Schnelltests 49721189992](https://github.com/spreyer-prog/sab-p/actions/runs/49721189992) failure (Job 153164902394: 1379 Tests, 9 Errors, 6 übersprungen; Syntax/JS success). Die fehlende Herkunftsmethode in zwei isolierten Testfixtures wird durch Ausführung des tatsächlichen Modellguards mit synthetischer Stücklistenhierarchie ersetzt; bestehende Assertions bleiben erhalten, zwei zusätzliche Negativtests. Community [49721189925](https://github.com/spreyer-prog/sab-p/actions/runs/49721189925) success: Job 153164901434, 383 reguläre native Tests, fünf PostgreSQL-Tests, beide Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Zusätzlich operativer Fehler: Projektfortschritt zählte eine widersprüchliche Bedarfsherkunft, obwohl die Bedarfsanzeige diese bereits als fehlerhaft meldete. Gemeinsame Herkunftsprüfung vor kaufmännischer Fortschrittsberechnung, passende Compute-Abhängigkeiten; keine Buchungs- oder Mengenänderung. Lokal an rekonstruierten gelesenen Methodenkörpern: 10 Prüfungen, Ausgang 1 reproduzierter fachlicher Fehler (4 offen/2 empfangen statt Fehlerhinweis), Kandidat 10/10 erfolgreich; Syntax dieser Ausschnitte geprüft. Bestehende native Herkunftsregression erweitert, neue CI noch offen. Kein vollständiger lokaler Checkout, kein lokales Odoo; Git-/Odoo.sh-DNS fehlgeschlagen, isolierter Chromium nach 18 s ohne DOM, keine authentifizierte Sitzung/Build-ID/Enterprise-Logs. Offener PR #1 unangetastet. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. Aggregation und revisionsübergreifende Abrechnung bleiben offen. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/PROJECT_REQUIREMENT_ORIGIN_PROGRESS_19.0.5.178.137.md).


### 16.12.2026 – 178.137: verbleibende CI-Regression des Projektfortschritts
Ausgang `c430fad66a0e7dcec49c60765188fbeb57ed9d0e`: Schnelltests 49729940767 mit 12 Fixture-Errors, native Community 49729940834 erfolgreich (383 Odoo, 5 PostgreSQL, 2 Mindestbestand), Aggregationsdiagnose 7 statt 3. Tatsächlicher Herkunftsguard im verbliebenen Testfixture eingebunden, lokale Wiederholung 18/18 erfolgreich, keine operative Änderung oder Versionsanhebung. Neue Gesamt-CI/Enterprise/GUI offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/PROJECT_REQUIREMENT_ORIGIN_PROGRESS_19.0.5.178.137.md).

### 16.12.2026 – 19.0.5.178.138: atomare direkte Bestellvorschlagserzeugung
Ausgang `b1275babff271ab88b18f90bd9fba9de45b97cde`: Schnelltests [49737770895](https://github.com/spreyer-prog/sab-p/actions/runs/49737770895) success (1384 Tests, 6 übersprungen), JS success; kein Community-Lauf für den reinen Testkorrektur-SHA. Direkte native Mehrlieferanten-Erzeugung jetzt mit eigenem Savepoint für Validierung, Mindestbestandsplanung, Lieferantensynchronisierung und alle Bestellungen. Fünf isolierte Methodenkörperprüfungen erfolgreich (Ausgang drei Failures); native Fehler-Injektionsregression ergänzt, noch nicht ausgeführt. Kein vollständiger Checkout oder Odoo-Laufzeit, Git-/Odoo.sh-DNS fehlgeschlagen; kein authentifizierter Browser/Enterprise-Logs. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. Aggregation 7→3 und Revisionsabrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_PURCHASE_BATCH_ATOMICITY_19.0.5.178.138.md).


### 16.12.2026 – 19.0.5.178.139: aktuelle Artikel-/Lieferantenberechtigung an der nativen Bestellgrenze
Ausgang `60cbdad919bbbd0b8e3a313da016db4d09b6f014`: Schnelltests [49747735134](https://github.com/spreyer-prog/sab-p/actions/runs/49747735134) und Community [49747735108](https://github.com/spreyer-prog/sab-p/actions/runs/49747735108) success; gelesene Logs: 1389 Python-Tests (6 übersprungen), JS success, 384 native Odoo-Tests, 5 PostgreSQL-Prüfungen und 2 Mindestbestandsproben PASS. Separate Aggregationsdiagnose weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Native Bestellerzeugung und offene Freigabe/Versand weisen jetzt nachträglich archivierte/fehlende Lieferanten, Kontakte, inaktive Produkte und fremdfirmengebundene Kontakte/Produkte ab. Bei offenen Bestellungen zählt die tatsächliche Bestellfirma. 13 isolierte Methodenkörperprüfungen erfolgreich (Ausgang sieben fehlende Sperren), zusätzliche explizite Firmenprüfung sowie 24 Prüfungen der zwei angepassten isolierten Testmodule erfolgreich; native Bestell- und Freigaberegressionen erweitert, noch nicht in neuer CI ausgeführt. Kein vollständiger lokaler Checkout, kein Odoo, Git-/Odoo.sh-DNS fehlgeschlagen, isolierter Chromium nach 12 s ohne DOM, kein authentifizierter Browser/Enterprise-Logs. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. Aggregation 7→3 und Revisionsabrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_SUPPLIER_ACTIVE_SCOPE_19.0.5.178.139.md).


### 16.12.2026 – 19.0.5.178.140: native Lieferantenpreisidentität

Ausgang `7c88f60b58cd5e77e4dd4d417a83d27b13355de1`: Schnelltests 49758517993 und Community 49758517827 success; tatsächlich gelesene Logs 1393 Python-Tests (6 übersprungen), 384 native Tests, 5 PostgreSQL-Tests, 2 Mindestbestandsproben PASS, separate Aggregation weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Native Synchronisierung sperrt falsche firmeninterne Lieferanten-/Produktzeiger und belegte Zielnummern, Auswahl prüft exakten lokalen Zeiger; explizite Preisstaffeln bleiben erhalten. 11 isolierte Kandidatenprüfungen erfolgreich, native Kandidatenregression und neue CI offen. Kein Odoo.sh-Login/Build-/Lognachweis; direkter Git-/DNS-Zugriff fehlgeschlagen. Keine historische oder produktive Datenänderung; keine operative Projektaggregation. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_SUPPLIERINFO_IDENTITY_19.0.5.178.140.md).


### 16.12.2026 – 19.0.5.178.141: beidseitige Bedarfsidentität bei Wareneingang
Ausgang `37f8861a65074c743f76bda105676507de03e262`: Schnelltests [49768009037](https://github.com/spreyer-prog/sab-p/actions/runs/49768009037) und Community [49768008982](https://github.com/spreyer-prog/sab-p/actions/runs/49768008982) completed/success; gelesene Logs: 1399 isolierte Python-Prüfungen einschließlich 6 übersprungener Tests, JavaScript success, 385 native Tests, fünf PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Separate Aggregationsdiagnose weiterhin KNOWN_FAIL_7_INSTEAD_OF_3, kein fachlicher Erfolg. Die bestehende operative direkte Wareneingangsprüfung verwendet nun dieselbe beidseitige Bestell-/Bedarfsidentitätsprüfung wie die Freigabe und prüft zusätzlich die Stücklistenherkunft. Ein fehlender Vorwärtslink bei noch bestehendem Rückwärtslink darf nicht als freie Lagermenge gebucht werden; doppelte Vorwärts-/Rückwärtszuordnungen werden abgewiesen. Acht lokale isolierte Prüfungen am rekonstruierten Methodenkörper bestanden (Ausgang fünf Failures, davon vier fehlende fachliche Sperren); native Regression für Öffnen, Sammelbuchung und native Validierung erweitert, noch nicht in Odoo ausgeführt. Git-/Odoo.sh-DNS fehlgeschlagen, Chromium nach 12 Sekunden ohne DOM, kein lokales Odoo, kein authentifizierter Browser/Build/Enterprise-Logs. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. Projektaggregation und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/RECEIPT_RECIPROCAL_LINKS_19.0.5.178.141.md).

### 16.12.2026 – Projektübergreifende Aggregationsabnahme (Testpaket, Modul 19.0.5.178.141)
Ausgang `ca2b2d05a153a13f31a0b24a80678aec38a9c650`: Schnelltests 49779659290 und Community 49779659192 success, tatsächliche Logs 1407 Python-Tests (6 übersprungen), 385 native Odoo-Tests, 5 PostgreSQL-Tests, 2 Mindestbestandsproben PASS. Separate 7→3-Diagnose weiterhin KNOWN_FAIL. Die Mindestbestands-Testhelfer prüfen jetzt native Mengen je tatsächlicher Bedarfszuordnung statt zwingend je separater Bestellzeile; bestehende Sollmengen, Einzelzuordnung und Kostenbasis bleiben geschützt. Zusätzliche reguläre Preis-Trennungsregression und unabhängige native projektübergreifende 2→1-Probe mit Teil-/Restlieferung, 6/4 Projektreservierungen und 5 freier Lagermenge. 10 lokale isolierte Logprüfertests erfolgreich; neue native Ausführung offen. Kein operativer Modellcode geändert, keine Aggregation umgesetzt, kein authentifizierter Odoo.sh-Zugang. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_CROSS_PROJECT_AGGREGATION_GATE_2026-12-16.md).


### 16.12.2026 – BMK in Einzelstückliste und Einkaufsdialog (19.0.5.178.143)
Ausgang `99963cb5b833110ea304dd60b70d8de98868b474`: Schnelltests [49802251888](https://github.com/spreyer-prog/sab-p/actions/runs/49802251888) completed/success, gelesener Python-Job 153437202195: 1.417 Tests einschließlich 6 übersprungener, JavaScript success. Community des zugehörigen Modulcode-Commits `82e71aa04a4d3c03cec36b72e0f31f87847b9cf7` [49802101676](https://github.com/spreyer-prog/sab-p/actions/runs/49802101676) failure: 0 failures, 1 error of 387 tests; tatsächlicher Traceback in neuer BMK-Regressionsmethode: Odoo TransactionCase.assertRaises akzeptiert hier keine Exception-Tupel (TypeError in issubclass). Die vorausgehenden BMK-Matrixassertionen wurden erreicht; Freigabesperre war durch den Testfehler noch nicht geprüft. Exakte vorhandene ValidationError-Sperre mit Savepoint statt Tupel prüfen. BMK zusätzlich in normaler technischer Einzelstücklistenmaske (nur Schrank, Entwurf) und je tatsächlicher Zuordnung im Einkaufsdialog schreibgeschützt anzeigen, aus eingefrorener Originalzeile statt Artikeltext oder Nachbarzuordnung. Audit, neue Zuordnung ohne BMK, bearbeitete Menge, unveränderte Angebots-/Technikreferenzen und kompilierte View in native Regression aufgenommen. Fünf lokale isolierte Methodenkörper-/XML-/Syntaxprüfungen erfolgreich, keine lokale Odoo-Laufzeit. Neue vollständige CI und native Abnahme offen. Chromium tatsächlich gesteuert, Navigation ERR_BLOCKED_BY_ADMINISTRATOR; Git-/Odoo.sh-DNS fehlgeschlagen, keine authentifizierte Sitzung/Enterprise-Logs/Build-ID. Keine historische oder produktive Datenänderung. Operative Mehrfachallokation und Revisionsabrechnung bleiben offen.

### 16.12.2026 – Verbindlicher Materialdialog statt nativer Katalog-Umgehung (19.0.5.178.144)
Ausgang `37c983e96dc26f07492402d890fd51de8bfc862e`: Schnelltests [49811458568](https://github.com/spreyer-prog/sab-p/actions/runs/49811458568) und Community [49811458584](https://github.com/spreyer-prog/sab-p/actions/runs/49811458584) completed/success; gelesene Logs: 1.419 isolierte Python-Prüfungen einschließlich 6 übersprungener, JavaScript success, 387 native Odoo-Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Die nativen Produkt-/Katalogkontrollen ließen trotz bestehendem expliziten Materialdialog unklassifizierte Entwurfszeilen zu. Odoo-19-Listenparser und Katalogmethoden geprüft: jetzt in SAB-P-Bestellungen beide generischen Produktzugänge ausblenden, direkt in der Positionsliste Artikel ergänzen mit dem bestehenden rollen- und statusgeprüften Dialog (Verwendung bewusst leer), Katalogaktion umleiten und veraltete Katalog-Mengenänderungen serverseitig abweisen. Normale native Bestellungen sowie Abschnitt/Notiz unverändert; keine pauschale zweite Freigabe. Sechs lokale isolierte Methodenkörper-/XML-Prüfungen bestanden; native Regression für reale Aktionen, unveränderte Bestellzeilen, kompilierte View und normale native Bestellung ergänzt. Kandidaten-CI und GUI/Enterprise noch nicht nachgewiesen. Direkter Git-/Odoo.sh-DNS fehlgeschlagen, Chromium nach 15 Sekunden ohne DOM, kein lokales Odoo/PostgreSQL, kein authentifizierter Browser/Build/Enterprise-Logs. Keine Änderung historischer/produktiver Daten. Projektübergreifende Mehrfachallokation und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_MATERIAL_ENTRY_19.0.5.178.144.md).


### 16.12.2026 – Gegenseitige Bestellzuordnung in Materialanzeigen (19.0.5.178.145)
Ausgang `27de090147f3dc7ff5e078870896f059d264beba`: Schnelltests [49824743788](https://github.com/spreyer-prog/sab-p/actions/runs/49824743788) und Community [49824743843](https://github.com/spreyer-prog/sab-p/actions/runs/49824743843) completed/success; gelesene Logs: 1.425 Python-Tests einschließlich 6 übersprungener, JavaScript-Job success, 388 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsprüfungen erfolgreich. Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Die bisherige operative Identitätsprüfung bei Freigabe und Wareneingang war in der Bedarfsanzeige, Projektfortschrittsberechnung und Gesamtmaterialmatrix nicht vollständig eingebunden. Dieselbe bestehende beidseitige Prüfung wird nun auch dort aufgerufen: keine scheinbar verlässliche Bestell-/Empfangsmenge oder Bestellreferenz bei zusätzlichem Rücklink oder doppeltem aktiven Vorwärtslink; andere gültige Matrixreferenzen bleiben sichtbar. Kein automatischer Reparaturversuch, keine Lager-/Buchungsänderung. Acht lokale isolierte Prüfungen zweier Kandidaten-Methodenkörper mit echter vorhandener Identitätslogik bestanden (fünf Fehler beim Vergleich ohne neue Aufrufe); kein lokales Odoo. Bestehende native Regressionen für synthetische Zusatz-/Doppellinks um die drei Anzeigepfade erweitert; neue vollständige CI und Enterprise/GUI noch offen. Chromium tatsächlich gesteuert, Navigation ERR_BLOCKED_BY_ADMINISTRATOR; Git-/Odoo.sh-DNS fehlgeschlagen, keine authentifizierte Sitzung/Build-ID/Enterprise-Logs. Die operative Mehrfachallokation ist weiterhin nicht implementiert; diese Korrektur nutzt die bestehende Zuordnungsregel und ist kein Aggregationsnachweis. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_MATERIAL_DISPLAY_IDENTITY_19.0.5.178.145.md).


### 16.12.2026 – 19.0.5.178.146: Matrix-Fixierung nach verfügbarer Breite

Ausgang `d353189228e22dde636b942d7dae61cc2017b956`: Schnelltests 49839277167 und Community 49839277306 success; 1429 Python-Tests inklusive 6 übersprungener Browsertests, 388 native Tests, 5 PostgreSQL-Tests, beide Mindestbestandsproben PASS. Aggregation weiterhin 7 statt 3 und 2 statt 1. Matrix-Spalten werden bei tatsächlich verfügbarer Breite bis 600 px nicht fixiert, auch bei breitem Desktopfenster mit Sidebar. Neue isolierte Chromium-Regression: Ausgang drei Subtestfehler, Kandidat fünf Layoutfälle einschließlich Resize und synthetischem UV3-Linkklick bestanden. Bestehende CI installiert Chromium/Playwright verpflichtend; neue CI und Enterprise/GUI offen. Kein historischer oder produktiver Datenzugriff. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATRIX_CONTAINER_LAYOUT_19.0.5.178.146.md).


### 16.12.2026 – 19.0.5.178.147: Projektname im Beschaffungs-Dashboard

Ausgang `504a7d49ac215c9d3da45c670f91213b55434b44`: Schnelltests 49852183860 rot (1430 Tests, zwei fehlgeschlagene Chromium-Subtests: 105 statt 240 px), Syntax und JavaScript success. Community 49852184061 success (388 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben); separate Aggregation weiterhin 7 statt 3 und 2 statt 1. CSS-Spezifitätskonflikt gezielt korrigiert; acht lokale synthetische Chromium-Varianten erfolgreich, vorher acht Fehlschläge. Bestehende Regression erweitert, neue CI und Odoo.sh/GUI offen. Keine historische oder produktive Änderung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/DASHBOARD_PROJECT_WIDTH_19.0.5.178.147.md).


### 16.12.2026 – 19.0.5.178.148: Physischer NTG-Umfang und EK-Konsistenz bei Kundenbeauftragung

Ausgang `455231064e59f9eba8adc61188344992bee2d5b6`: Schnelltests 49876763600 und Community 49876763570 success (1430 Python-Tests ohne Skip, 388 native Odoo, 5 PostgreSQL, 2 Mindestbestandsproben). Native Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Gemeinsame physische Scope-Prüfung vor Kundenentscheidung und im dokumentierten Nachtragsstatus; kein mehrfacher oder einseitig entfernter Materialumfang als gültige Beauftragung, auch Einzelkomponenten-EK gegen kalkulierten EK geprüft. Acht lokale isolierte Prüfungen bestanden, Ausgang sechs Failures; native Regression erweitert, Kandidaten-CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine Aktivierung der revisionsübergreifenden Abrechnung oder operative Projektaggregation. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NTG_APPROVAL_PHYSICAL_COST_SCOPE_19.0.5.178.148.md).


### 16.12.2026 – 19.0.5.178.149: teilweise fehlende Restbewegung derselben Bestellposition

Ausgang `ac2b671a1d8c2934dbd230faec55ff56acbc217d`: Schnelltests 49890686437 und Community 49890686429 success (1434 Python ohne Skip, 388 native Odoo, 5 PostgreSQL, 2 Mindestbestandsproben PASS). Beide Aggregationsdiagnosen weiterhin fehlgeschlagen. Operative Erkennung und explizite exakte Wiederherstellung einer fehlenden Teilmenge im bestehenden direkten Wareneingang, ohne alte Bewegungen zu verändern oder Ware zu buchen. Zehn lokale isolierte Prüfungen bestanden; native Regression ergänzt, neue CI/Odoo.sh/GUI noch offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/RECEIPT_PARTIAL_GAP_19.0.5.178.149.md).


### 16.12.2026 – 19.0.5.178.150: Restwareneingang bei kompatiblen Verpackungseinheiten

Ausgang `4bfc45280264dc30826897b74f03e2447bf6b52a`: Schnelltests [49902204614](https://github.com/spreyer-prog/sab-p/actions/runs/49902204614) success, tatsächlich gelesenes Python-Log 1437 Tests ohne Fehler, Syntax-/JavaScript-Jobs success. Community des vorherigen Modulcommits [49901790069](https://github.com/spreyer-prog/sab-p/actions/runs/49901790069) scheiterte beim Docker-Imageabruf (toomanyrequests), kein nativer Test erreicht. Bisherige Erkennung und exakte Wiederherstellung teilfehlender offener Bewegungen waren auf identische Bestell-/Lagereinheiten begrenzt. Jetzt kompatible Einheiten je Bewegung exakt in Lagereinheit und unabhängig in nativ gerundete Bestelleinheit umrechnen; native kumulative Beschaffungsmenge separat abgleichen. Nur die fehlende physische Restmenge wird neu angelegt, vorhandene/historische Bewegungen und Bestellmenge bleiben unverändert. 11 lokale isolierte Prüfungen der Kandidatenfunktionen mit Testdoppeln bestanden; Ausgang ein Failure und vier Errors, Syntax der lokalen Ausschnitte geprüft. Bestehende isolierte Fixtures und native synthetische Verpackungsregression ergänzt; neue CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung. Projektaggregation und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/RECEIPT_PARTIAL_PACK_GAP_19.0.5.178.150.md).


### 16.12.2026 – 19.0.5.178.151

Kandidat für explizite Wareneingangskorrektur mit nativer Gegenbewegung, Pflichtbegründung, Audit und transaktionaler Wiederöffnung des Restwareneingangs. 14 isolierte Prüfungen erfolgreich; neue native Regression und GUI-Abnahme offen. Ausgang .150: 1440 isolierte, 390 native Odoo-Tests, 5 PostgreSQL-Paralleltests und 2 Mindestbestandsprüfungen erfolgreich. Aggregationsdiagnosen bleiben 7 statt 3 und 2 statt 1. Details und Einschränkungen: [RECEIPT_CORRECTION_19.0.5.178.151.md](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/RECEIPT_CORRECTION_19.0.5.178.151.md). Keine vollständige Abnahme.


### 17.12.2026 – 19.0.5.178.152: native ACL der Wareneingangskorrektur

Ausgang `66728e643054573e03b8431fc725cb4943c0ac56`: Schnelltests 49927046840 erfolgreich (1454 Python-Tests); Community 49927046726 rot (0 failed, 1 error of 391), fehlende native Unlink-ACL des Retourendialogs. Eng begrenzte interne Bereinigung nur des eigenen transienten Dialogs nach gebuchter, eindeutig verknüpfter Gegenbewegung; keine neue ACL, keine Erhöhung von Buchungsrechten, bestehender Savepoint und Audit bleiben erhalten. Sechs isolierte lokale Kandidatenprüfungen erfolgreich, native Wiederholungsregression ergänzt; neue CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung, keine Bestellaggregation. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/RECEIPT_CORRECTION_ACL_19.0.5.178.152.md).

### 17.12.2026 – 19.0.5.178.153: manuelle NTG-Auswahl mit mitgesendetem LV-Code

Ausgang `c73c53224b5da55fd9c9bd29528310016f6b89e9`: Schnelltests [49935745036](https://github.com/spreyer-prog/sab-p/actions/runs/49935745036) success (1460 Python-Tests); Community [49935745110](https://github.com/spreyer-prog/sab-p/actions/runs/49935745110) success (391 echte Odoo-Tests einschließlich Wareneingangskorrektur, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS). Beide separaten Aggregationsdiagnosen weiterhin KNOWN_FAIL. Neue NTG aus ungeklärter alter Zeile mit manuellem Haken und gleichzeitig übermitteltem LV-Code aktiviert nun beim Speichern und bei Neuanlage mit altem Versionsflag dieselbe Rechenversion wie die vorhandene neue NTG-Auswahl. Bestehende Preisregister und historische Angebote bleiben unverändert. 18 lokale isolierte Prüfungen bestanden; zwei native Regressionen ergänzt, neue CI und Odoo.sh/GUI noch offen. Keine vollständige Abnahme. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NTG_MANUAL_SUBMITTED_LV_19.0.5.178.153.md).


### 17.12.2026 – 19.0.5.178.154: Restkorrekturmenge am tatsächlichen Wareneingang
Ausgang `8e8abfed4190b3ae8bc19652bbb5ccc40f61d3ad`: Schnelltests [49945962415](https://github.com/spreyer-prog/sab-p/actions/runs/49945962415) und Community [49945962276](https://github.com/spreyer-prog/sab-p/actions/runs/49945962276) completed/success; gelesene Logs 1465 Python-Tests, 393 native Odoo-Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Beide separaten Aggregationsproben weiterhin KNOWN_FAIL. Korrekturdialog zeigt bereits zurückgebuchte und noch korrigierbare physische Menge mit Lagereinheit, getrennt von Eingabeeinheit; gemeinsamer exakter Mengen-/Retourenprüfer am tatsächlichen Buchungspfad. Unvollständige, offene oder widersprüchliche Retouren werden nicht als gültige Nullmenge behandelt. 11 lokale isolierte Prüfungen des Kandidatenhelfers bestanden; native Mehrfachkorrekturregression erweitert, neue CI und GUI/Odoo.sh noch offen. Keine historische oder produktive Datenänderung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/RECEIPT_CORRECTION_BALANCE_19.0.5.178.154.md).


### 17.12.2026 – 19.0.5.178.155: Preisvollständigkeit im Materialfreigabedialog und Live-GUI-Technikfreigabe
Ausgang `2b05791c5c09a5db06d18c0abba52f3a0d612a26`: Schnelltests 49970617709 und Community 49970617659 success (1479 Python, 393 native Odoo, 5 PostgreSQL, 2 Mindestbestandsproben PASS). Tatsächlich gelesener GUI-PASS für UV1=6/UV2=6/UV3=9, Angebots-EK 180, aktuell 210, Revision +1. Separate Aggregation weiterhin 7 statt 3 und 2 statt 1. Freigabedialog zeigt bei fehlenden verbindlichen Preisen keine irreführenden numerischen Einsparungen mehr; vorhandene Freigaberegeln unverändert. Acht lokale isolierte Prüfungen bestanden; native Regression und erweiterter echter Browserpfad für UV3-Kostenreview/Freigabe ergänzt, Kandidaten-CI und Enterprise/GUI offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_REVIEW_PRICE_VISIBILITY_19.0.5.178.155.md).

### 17.12.2026 – 19.0.5.178.156: Freigabedialog / Transient-Cache

Ausgang `8084b714d21cfcd74f1afba2e21d9e4f6b2968f2`: Schnelltests [49979313606](https://github.com/spreyer-prog/sab-p/actions/runs/49979313606) success, 1487 Python; Community [49979313563](https://github.com/spreyer-prog/sab-p/actions/runs/49979313563) rot (1 failed, 0 errors of 394), tatsächlicher Fehler `current_price_complete` bleibt nach Preisänderung im gleichen Transient-Cache True. Odoo-19-Quellcode bestätigt absichtliche Abhängigkeitsgrenze. Operativer Browser-Lesepfad aktualisiert zusammengehörige Anzeigefelder, veralteter Prüfstand warnt und sperrt Freigabe; serverseitig unveränderter Fingerprint und aktuelle Preisbasis statt transientem Cache. Acht isolierte lokale Kandidatenprüfungen erfolgreich (Ausgang zwei Failures/drei Errors); native Regression und View-Test ergänzt, Kandidaten-CI und echte GUI-Freigabe offen. Keine historische/produktive Änderung. Aggregation und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_REVIEW_REFRESH_19.0.5.178.156.md).


### 17.12.2026 – 19.0.5.178.158: direkte Materialmatrix-Dialoge
Ausgang `2286c24dabe7db4dc488d86e817905df2c473d21`: Schnelltests 49996603383 success (1496 Python), Community 49996603156 rot; 396 reguläre native Tests erfolgreich und Live-Mengenprüfung PASS, sichtbarer UV3-Kostenvergleich nach Linkklick nicht erreicht. Odoo 19 Action-Service benötigt bei direktem ORM-Aufruf explizite views; fehlendes Attribut auch in Einkaufs- und Lieferantendialogen korrigiert, Rollen und Buchungsregeln unverändert. Vier lokale isolierte Methodenprüfungen bestanden; native Regression erweitert, Kandidaten-CI und GUI/Odoo.sh noch offen. Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_DIALOG_ACTION_19.0.5.178.158.md).


### 17.12.2026 – 19.0.5.178.159
Direkter Übergabedialog je freigegebenem Verteiler aus der Materialmatrix; native Regression und reale Einkaufs-GUI-Prüfung ergänzt. Ausgang .158: Community-GUI-Technikfreigabe nachgewiesen; Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Neue native/GUI-Abnahme und Enterprise offen. Details: [Materialmatrix-Übergabe]( MATERIAL_MATRIX_HANDOVER_19.0.5.178.159.md).

### 17.12.2026 – 19.0.5.178.160: reine Einkaufsrolle in der Materialmatrix
Ausgang `45b6e85b57b0a61dd93e7235e6cc34c9c5767e77`: Schnelltests [50015651876](https://github.com/spreyer-prog/sab-p/actions/runs/50015651876) success; Community [50015651641](https://github.com/spreyer-prog/sab-p/actions/runs/50015651641) rot trotz 396 regulärer nativer Tests ohne Fehler, beider Mindestbestandsproben PASS und erfolgreicher Live-Technikfreigabe sowie UV3-Übergabe. Aus tatsächlichem Serverlog und Screenshot: der reine Einkäufer konnte die Paketmaske wegen Zugriff auf `sab.project.bom.production_order_ids` nicht laden. Der abgeleitete Fertigungszähler erhält denselben ORM-Leseumfang wie Fertigungsaufträge; Listen-/Formansicht und Produktionsaktion entsprechend eingeschränkt, keine ACL-Erweiterung oder sudo. Native Rollenregression ergänzt, unveränderte Live-Einkaufsprüfung bleibt verpflichtend. Vier lokale isolierte AST/XML-Prüfungen an Kandidatenfragmenten erfolgreich; neue CI/GUI und Odoo.sh nicht vorab nachgewiesen. Aggregationsproben weiterhin 7 statt 3 und 2 statt 1; revisionsübergreifende Abrechnung offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_BUYER_PRODUCTION_SCOPE_19.0.5.178.160.md).

### 17.12.2026 – 19.0.5.178.161: operative Einkaufs-Materialmatrix sichtbar
Ausgang `7c27239e4521230df06dae19535c77db865e8fac`: Schnelltests [50025787435](https://github.com/spreyer-prog/sab-p/actions/runs/50025787435) success (1501 Python-Testfälle), Community [50025787353](https://github.com/spreyer-prog/sab-p/actions/runs/50025787353) rot trotz 397 regulärer nativer Tests ohne Failures/Errors, 5 PostgreSQL-Tests, 2 Mindestbestandsproben PASS und erfolgreicher Live-Technikfreigabe/Übergabe. Käuferformular öffnet, aber vorhandene View blendet Matrix gerade für cabinet-first aus. Bestehendes Matrix-Widget einmalig im Beschaffungspaket vor die Stammdaten verschoben und sichtbar gemacht, keine Berechtigungs- oder Buchungsänderung. Vier isolierte XML-Fragmentprüfungen erfolgreich; Quellcode-/native View-Regression und echte Browserprüfung ergänzt. Kandidaten-CI/Einkaufs-GUI/Enterprise offen; native Aggregation weiterhin 7 statt 3 / 2 statt 1, revisionsübergreifende Abrechnung offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_PURCHASING_VISIBILITY_19.0.5.178.161.md).


### 17.12.2026 – 19.0.5.178.164: Lieferantenstatus und dauerhafte Zuordnung
Ausgang `ea887886f8bb7e64c4ada5e2c9775c2d27da71a4`: Schnelltests 50068927280 / Community 50068927265 success; 1515 Python, 398 native Tests, 5 PostgreSQL, 2 Mindestbestandsproben PASS. Matrix-GUI 60/90/100 und Lieferantendialog mit Verwerfen PASS. Beide Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Operative Matrix kennzeichnet fehlende/nicht auswählbare/ungeklärte Lieferantenzuordnung anhand vorhandener Kandidatenregel. 8 isolierte lokale Helferprüfungen erfolgreich; neue Rollen-/Rendererregression und positive Browser-Zuordnung (60/90/80) ergänzt. Kandidaten-CI, Enterprise und vollständige Abnahme offen. [Nachweis](MATERIAL_MATRIX_SUPPLIER_STATUS_19.0.5.178.164.md). Keine native Aggregation, keine historische oder produktive Datenänderung.


### 19.12.2026 — 19.0.5.178.209
Operative erneute dokumentierte Nichtabrechnungsentscheidung bei abweichendem Materialstand, mit unverändertem Erstnachweis, rollenbezogener Aktion und erneutem Snapshot-Abgleich. Details, Testnachweise und offene Grenzen: [PURCHASE_NTG_NO_BILL_REASSESSMENT_19.0.5.178.209.md](PURCHASE_NTG_NO_BILL_REASSESSMENT_19.0.5.178.209.md). Native Kandidaten-CI/Enterprise-/GUI-Abnahme noch offen; projektbezogene Aggregation und verbindliche revisionsübergreifende Abrechnung nicht gelöst.


### 19.12.2026 – Mindestbestand .210

Explizite freie Lagerzugänge mit nativen Bewegungs- und SAB-P-Spiegelnachweisen operativ in gemeinsame Mindestbestandsauffüllung eingebunden; keine Änderung von Lagerhistorie oder Projektreservierungen. 7 isolierte Kandidatentests erfolgreich, 2 native Regressionen ergänzt (CI/Enterprise noch nicht nachgewiesen). Ausgang .209 reguläre CI erfolgreich, projektbezogene Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Details und Abnahmegrenzen: [MINIMUM_STOCK_EXPLICIT_FREE_RECEIPTS_19.0.5.178.210.md](MINIMUM_STOCK_EXPLICIT_FREE_RECEIPTS_19.0.5.178.210.md).


## 19.12.2026 – 19.0.5.178.211: gemeinsame Auffüllung nach Projektretouren

- [x] Ausgangs-SHA bcd47c9162ca0d605e927814743d99df6bdb9515: GitHub-Schnelltests und reguläre Community-Integration erfolgreich; getrennte Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1.
- [x] Operative Planung um exakt belegte Projektretouren mit nachvollziehbarer ursprünglicher Aufteilung, Entnahme, Reservierungsfreigabe und tatsächlicher Ersatzversorgung erweitert; 10 isolierte Journalprüfungen und 2 rekonstruierte Methodenprüfungen lokal erfolgreich.
- [ ] Neue native Retouren-/Ersatzlieferungsregressionen in der Community-CI und Odoo.sh nachweisen; praktische Rollenabnahme, weitere Mehrlager-/Parallelfälle und offene Ersatzbewegungen separat prüfen. Keine historischen Korrekturen.
- [ ] Native projektbezogene Mehrfachallokation, revisionsübergreifende Nachtragsabrechnung und Enterprise-Gesamtabnahme weiterhin offen.
[Paketnachweis](MINIMUM_STOCK_BOUND_PROJECT_RETURNS_19.0.5.178.211.md).


## 19.12.2026 – 19.0.5.178.212: Mindestbestandsplanung nach echter Kommissionierung

- [x] Ausgang 88d0bf3284e7ff1beaeded558c7c7c3cb68c8168: Schnelltests/Community success; 428 native Tests mit 0 Fehlern, 8 PostgreSQL-Tests, beide Mindestbestandsdiagnosen PASS.
- [x] Operative native Mengenplanung für nachweislich abgeschlossene direkte SAB-P-Kommissionierung erweitert: exakte native Zuordnung und passende Freigabe-/Entnahmebuchungen, physische Quants und Reservierungen. Elf isolierte Kandidatenprüfungen erfolgreich.
- [ ] Zwei neue native Kommissionierungsregressionen sowie vollständige Kandidaten-CI, Enterprise-/Rollenabnahme nachweisen. Mehrlager, nicht belegte Entnahmen und Kommissionierungsrückbuchungen weiter gesperrt.
- [ ] Native projektbezogene Aggregation (7 statt 3 und 2 statt 1), revisionsübergreifende Abrechnung und Gesamtfreigabe offen.
[Paketnachweis](MINIMUM_STOCK_COMMISSION_HISTORY_19.0.5.178.212.md).


### 19.12.2026 – 19.0.5.178.213: tatsächlicher Produktionslagerort im Kommissionierungsabgleich
Ausgang `e598537883c59e2d769811bf923fda5488febea9`: Schnelltests 50538297549 success (1814 Python, 21 JS), Community 50538297550 failure (0 failed, 2 errors of 430; fehlende XML-ID stock.stock_location_production in beiden neuen Kommissionierungsregressionen). Lesender Abgleich verwendet tatsächlichen abgeschlossenen Picking-Zielort mit Firmen-, Nutzungs-, Lese- und Move-Identitätsprüfung statt Legacy-XML-ID. 8 lokale isolierte Prüfungen bestanden (Ausgang: 3 Errors); beide nativen Regressionen bleiben aktiv und um Zielortassertionen erweitert. Kandidaten-CI/Enterprise offen; keine historische/produktive Änderung, native Aggregation und revisionsübergreifende Abrechnung nicht gelöst. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MINIMUM_STOCK_COMMISSION_DESTINATION_19.0.5.178.213.md).


### 19.12.2026 – 19.0.5.178.214: Lieferantenreferenz im Bestelltext
Ausgang `bc3039292a0b4bd6668c401de44c8ba99f55822b`: beide CI-Workflows success (1817 Python, 21 JS, 430 native Odoo-Tests, 8 PostgreSQL-Tests, beide Mindestbestandsproben PASS). Beide Aggregationsproben KNOWN_FAIL. Operative einzeilige Lieferantenreferenz vor Projektbestellerzeugung und neue nicht gespeicherte Bestelltextspalte für Projekt-/Lagerartikel. Sieben isolierte Kandidatenprüfungen erfolgreich, bestehende native Regressionen erweitert; Kandidaten-CI, GUI und Enterprise noch offen. Keine historische oder produktive Änderung. [Nachweis](NATIVE_ORDER_SUPPLIER_REFERENCE_19.0.5.178.214.md).


### 20.12.2026 – 19.0.5.178.215: Lieferantenreferenz und Schnelltestreparatur
Ausgang `0abf93bdc5f8df0025fda6e1e182c7f6b760d63b`: Schnelltests 50550500022 failure (1824 Python-Tests, 3 Harness-Errors), Community 50550499979 success (430 native Tests, 8 PostgreSQL, 2 Mindestbestandsproben); separate Aggregationsproben KNOWN_FAIL. Tatsächlicher Validator im isolierten Beschreibungstest geladen, fehlende Nummer muss abbrechen. Lagerzusatz prüft alle Zeilenumbrüche und doppelte Referenz bereits vor nativer Anlage. Sechs lokale Beschreibungstests und vier Lagerreferenztests erfolgreich, native Wizard-Regression erweitert. Kandidaten-CI und Enterprise/GUI offen, keine Bestellaggregation, historische oder produktive Datenänderung. [Nachweis](NATIVE_SUPPLIER_REFERENCE_VALIDATION_19.0.5.178.215.md).

### 20.12.2026 – 19.0.5.178.216: gebundene erste Nichtabrechnungsentscheidung
Ausgang `f5c05d04adfdad7c05784479ea30f1a7d1fb6f5a`: Schnelltests 50556562712 und Community 50556562661 success; 1831 Python-Tests ausgeführt, 430 native Tests ohne Fehler, 8 PostgreSQL-Tests, 2 Mindestbestandsproben PASS; beide Aggregationsdiagnosen KNOWN_FAIL. Operativ gespeicherte Erstbegründung an exakten aktiven Materialstand gebunden; bei Abweichung keine Entscheidung, erneute Prüfung nötig. 6 isolierte lokale Kandidatenprüfungen erfolgreich, native Regression erweitert. Kandidaten-CI und Enterprise/GUI offen, keine native Aggregation und keine verbindliche revisionsübergreifende Abrechnung. [Nachweis](PURCHASE_NTG_INITIAL_NO_BILL_SCOPE_19.0.5.178.216.md).


### 20.12.2026 – 19.0.5.178.217: Kundenbeauftragungsnachweis für den geprüften Nachtragsumfang
Ausgang `01de88c09977d8adf4e28a8c4de83d19195719b6`: Schnelltests 50561712081 und Community 50561712061 success; 1837 Python-Tests ausgeführt, 21 JS, 430 native Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, beide Mindestbestandsproben PASS. Beide Aggregationsdiagnosen KNOWN_FAIL. Operative Nachweiserfassung und dokumentierte Kundenbeauftragung nutzen denselben exakten Material-/NTG-Kalkulationssnapshot; alte oder veränderte Nachweise sperren die Entscheidung bis erneuter Prüfung und Speicherung. Acht isolierte lokale Kandidatenprüfungen erfolgreich, bestehende native Regression erweitert. Kandidaten-CI, Enterprise und GUI offen. Keine historische oder produktive Änderung, keine native Aggregation, keine verbindliche revisionsübergreifende Fakturierung. [Nachweis](PURCHASE_NTG_CUSTOMER_EVIDENCE_SCOPE_19.0.5.178.217.md).


### 19.0.5.178.218 – Eindeutiger Fertigproduktbestand bei nativer Reservierung

Basis `46ea66dfb9ff7aeb685982f8d09d7c502ac1aec5`: Schnelltests [50567960217](https://github.com/spreyer-prog/sab-p/actions/runs/50567960217) und Community [50567960260](https://github.com/spreyer-prog/sab-p/actions/runs/50567960260) success; 1845 Python, 21 JS, 430 reguläre native Odoo-Tests, 8 PostgreSQL-Prüfungen, zwei Mindestbestandsproben PASS. Aggregation weiterhin 7 statt 3 und 2 statt 1. Anzeige und tatsächliche nichtstrikte native Reservierung verwenden die identische Eignungsdomain für lose firmeneigene Fertigprodukte. Scope auf geschützte direkte Move-Reservierung begrenzt; strikte Quant-Operationen, normale Lagerbewegungen und Rücknahmen bleiben unverändert. Sechs isolierte Fragmenttests bestanden, bestehende native Liefer-/Retourenregression erweitert, neue native CI und Enterprise/GUI offen. Odoo.sh-Navigation blockiert; kein vollständiger lokaler Checkout oder Odoo-Laufzeit. Keine historischen oder produktiven Datenänderungen. [Nachweis](CABINET_ELIGIBLE_NATIVE_RESERVATION_19.0.5.178.218.md)


### 20.12.2026 – Schnelltestreparatur Fertigproduktbestand (Modul 19.0.5.178.218)
Ausgang `6ec1bf03b3c3a4eef55b8209b213829d20df2061`: Schnelltests 50572449016 failure, 1851 Python-Tests, 1 NameError im AST-Test; JS success. Community 50572449017 success, 430 reguläre Odoo-Tests, 8 PostgreSQL, 2 Mindestbestandsproben PASS, native Aggregation weiterhin 7 statt 3 und 2 statt 1. Test lädt tatsächlichen Eignungshelfer und prüft zusätzliche Domainkriterien; lokal Ausgang 1 Error, Kandidat 5/5 PASS. Kein produktiver Modellcode geändert; Modulversion bleibt .218. Neue CI und Enterprise-Abnahme offen. [Nachweis](CABINET_STOCK_READINESS_TEST_FIX_2026-12-20.md).


### 20.12.2026 – Persistenznachweis in nativen Aggregationsproben (Modul unverändert 19.0.5.178.218)
Ausgang `a8c9378781293a6ba036014a164fe791029183aa`: Schnelltests 50577257887 success (1851 Python, 21 JS); keine neue Community-CI für den Ausgang, letzter Community-Lauf 50572449017 am Vorgänger mit 430 nativen Tests ohne Fehler, 8 PostgreSQL-Tests und beiden Aggregationsdiagnosen KNOWN_FAIL. Die beiden nativen Lifecycle-Proben prüfen nun zusätzlich die tatsächlichen persistierten Allokationen pro Bedarf und ihre unveränderten Identitäten/Mengen über Bestätigung, Wareneingang, Retouren, Wiederöffnung und Rechnung (7→3). Unterschiedliche Preise bleiben in einer bestehenden regulären nativen Regression getrennt und persistiert. Sechs lokale isolierte Assertionstests bestanden; neue native CI und Odoo.sh-Abnahme offen. Keine operative Aggregation, keine historische oder produktive Änderung. [Nachweis](NATIVE_AGGREGATION_ALLOCATION_ACCEPTANCE_2026-12-20.md).

### 20.12.2026 – 19.0.5.178.219: Verbindliche Originalaufteilung bei nachverfolgten Projektretouren
Ausgang `d4cecd58dcd9596e3f8a648ecddc790c4c4ad023`: Schnelltests 50583075085 und Community 50583075050 success; 1857 Python, 21 JS, 430 reguläre Odoo-Tests, 8 PostgreSQL, 2 Mindestbestandsproben. Aggregation weiterhin 7 statt 3 und 2 statt 1. Neue nachverfolgte Projektretouren benötigen beim Dialog, nativen Buchungseinstieg und Ledgerabgleich den nachgewiesenen ursprünglichen Projekt-/Freilageranteil; kein Legacy-Fallback. 13 isolierte lokale Methodenkörperprüfungen erfolgreich (Ausgang 5 Fehler), native Regression erweitert; neue CI, Odoo.sh und GUI offen. Keine historischen/produktiven Änderungen. [Nachweis](TRACKED_RETURN_RECEIPT_EVIDENCE_19.0.5.178.219.md).


### 20.12.2026 – 19.0.5.178.220: Retouren-Ledger bei Wiederholung und Folgekorrektur
Ausgang `7279a1079d2acaa16b1c3646222eb8bb1c20e6aa`: Schnelltests 50588336230 und Community 50588336125 success; 1861 Python, 21 JS, 430 reguläre native Tests, 8 PostgreSQL, 2 Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben weiter 7 statt 3 und 2 statt 1. Operative Retourenbrücke verifiziert vorhandene Entnahme-/Freigabeereignisse vor Wiederholungsrückkehr und Folgekorrektur; für nachverfolgte neue Retouren kein Legacy-Fallback bei fehlendem Ursprungslink. 19 isolierte Tests mit tatsächlichen Kandidatenmethoden bestanden (11 fehlgeschlagene Sollprüfungen im Ausgang); native Regression erweitert, neue CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine native Aggregation. [Nachweis](TRACKED_RETURN_LEDGER_REPLAY_19.0.5.178.220.md).


### 20.12.2026 – 19.0.5.178.221: Atomare Wareneingangs-/Retourenbuchungsgrenze
Ausgang `5cd5f8eed7f9217df694cbbbfc1dfb6366330dab`: Schnelltests 50594151843 und Community 50594151819 success; 1866 Python, 21 JS, 430 reguläre native Tests, 8 PostgreSQL, 2 Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben weiter 7 statt 3 und 2 statt 1. Eigene Savepoints für geschützte native Lieferantenbuchung (beide Einstiege) und Retourenwizard, auch bei vom Aufrufer abgefangenem Fehler; Rechnungssperre unverändert. Fünf isolierte Kandidatentests erfolgreich (Ausgang sechs fehlgeschlagene Assertions/Subtests); native Regression erweitert, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine native Aggregation. [Nachweis](docs/NATIVE_RECEIPT_BOOKING_ATOMICITY_19.0.5.178.221.md).


### 20.12.2026 – 19.0.5.178.222: Atomare Lieferantenstammdaten-Synchronisierung
Ausgang `cbb72b35b0b5197e7316c69f557f30974f073626`: Schnelltests 50599320801 und Community 50599320789 success; 1871 Python, JS erfolgreich, 430 reguläre native Tests, 8 PostgreSQL, 2 Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben weiter 7 statt 3 und 2 statt 1. Gemeinsame Savepoints bei Anlage/Änderung von SAB-Lieferanten und Lieferantenartikeln einschließlich nativer Partner-/Preislistensynchronisierung. Vier isolierte Kandidatentests erfolgreich (Ausgang vier fehlgeschlagene Subtests); native Regression erweitert, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historischen/produktiven Änderungen oder native Aggregation. [Nachweis](SUPPLIER_MASTER_SYNC_ATOMICITY_19.0.5.178.222.md).

### 20.12.2026 – 19.0.5.178.223: Atomare native Bestelllebenszyklus-Grenze
Ausgang `54f2deee5be37b566a7bbde7f8218ebb9d10ce44`: Schnelltests 50603960078 und Community 50603960120 success; 1875 Python, JS erfolgreich, 431 reguläre native Tests, 8 PostgreSQL, zwei Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben weiter 7 statt 3 und 2 statt 1. Gemeinsame Savepoints bei Bestätigung, Freigabe, Storno und nativer Löschung geschützter Bestellungen/Positionen. Fünf isolierte lokale Kandidatentests erfolgreich (Pass-through ohne neue Savepoints zehn fehlgeschlagene Assertions/Subtests), drei native Regressionen ergänzt; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine native Aggregation. [Nachweis](NATIVE_PURCHASE_LIFECYCLE_ATOMICITY_19.0.5.178.223.md).


### 20.12.2026 – Native Bestelllebenszyklus-CI korrigiert (Modul 19.0.5.178.223 unverändert)
Ausgang `2cb9215508e0a4d8509ce1fa5cc7655b3e992a12`: Schnelltests 50610269341 success (1880 Python, JS success); Community 50610269376 failure, 2 fehlgeschlagene Subtests bei 434 regulären Tests. Native Bestätigung erreicht die bisher gepatchte Bedarfssynchronisierung nicht; Folgeprüfung mit falschem Ausgangsstatus. Regression auf tatsächlich ausgeführte Auditpfade umgestellt, drei Übergänge und Rückabwicklung inkl. Audit, Bestandsbewegungen und Allokation geprüft bzw. in der neuen nativen Regression vorgeschrieben. Lokale Methodensyntax erfolgreich, native Kandidaten-CI noch offen. Keine Änderung der operativen Geschäftslogik, keine native Aggregation, keine historische oder produktive Änderung. [Nachweis](NATIVE_PURCHASE_LIFECYCLE_CI_FIX_2026-12-20.md).

### 20.12.2026 – 19.0.5.178.224: Kundengutschrift vor nativer Buchung
Ausgang `01a28d16ba00845addb674ccdc0a6cf0530a963f`: Schnelltests 50615838334 / Community 50615838304 success, 1880 Python, 21 JS, 434 reguläre native Tests, 8 PostgreSQL, zwei Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Neue operative Prüfung verknüpfter Kundengutschriften vor _post gegen exakte Vertragspositionsidentität, native Einheit und bereits netto fakturierte Menge/Betrag; kumulative Gutschriften unter vorhandener Abrechnungssperre. 14 isolierte lokale Kandidatentests erfolgreich, vorhandene native Regression erweitert; neue CI/Enterprise noch offen. Keine historische oder produktive Datenänderung. Keine native Bestellaggregation und keine revisionsübergreifende NTG-Abrechnung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/PURCHASE_NTG_REFUND_POSTING_19.0.5.178.224.md).


### 20.12.2026 – 19.0.5.178.225: Atomare native Kundenbelegbuchung
Ausgang `b7d09daf0eb172297b7b4cdaffb506a74d68c1df`: Schnelltests [50621663101](https://github.com/spreyer-prog/sab-p/actions/runs/50621663101) und Community [50621663115](https://github.com/spreyer-prog/sab-p/actions/runs/50621663115) abgeschlossen/success; tatsächlich gelesene Logs: 1894 Python-Tests, 21 JS, 434 reguläre native Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, 4 reale ORM-Parallelszenarien, beide Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Native Kundenrechnungen/Gutschriften mit SAB-Projektbezug erhalten einen gemeinsamen Savepoint für Abrechnungssperren, Prüfung und native Buchung; verknüpfte Projektgutschriften nehmen die Abrechnungssperre auch vor dem ersten sichtbaren Nachtrag. 5 isolierte Methodenkörperprüfungen erfolgreich (Ausgang: 3 Failures); bestehende native Regression um zwei Szenarien erweitert, Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung, keine native Aggregation und keine revisionsübergreifende Fakturierung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/PURCHASE_NTG_POST_ATOMICITY_19.0.5.178.225.md).


### 20.12.2026 – 19.0.5.178.226: Firmenwährung bei nativer Materialbestellung
Ausgang `5ced048d79d8f6fbae2f55b8ceadbebc75fa01a7`: Schnelltests 50628496210 / Community 50628496140 success; tatsächlich gelesene Logs: 1899 Python, 21 JS, 434 reguläre native Odoo-Tests, 8 PostgreSQL, 4 reale ORM-Parallelfälle, beide Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Operative RFQ-Erzeugung weist abweichende Lieferantenwährung ausdrücklich ab und übergibt Firmenwährung; bestehende Quellenprüfung vor Freigabe/Versand blockiert offene projektgebundene Bestellungen in Fremdwährung. 20 isolierte Kandidatentests erfolgreich (Ausgang: 2 Failures, 1 Error); zwei vorhandene native Regressionen erweitert, neue CI und Enterprise/GUI offen. Keine automatische Fremdwährungsumrechnung, keine Änderung historischer oder produktiver Daten, keine native Aggregation. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_PURCHASE_CURRENCY_SCOPE_19.0.5.178.226.md).


### 20.12.2026 – 19.0.5.178.227: Wareneingangs-EK in Firmenwährung
Ausgang `74a73762cdc91eefbe2579c2803d71f5efdc1da5`: Schnelltests 50634335495 / Community 50634335544 success; Logs: 1902 Python-Tests gemeldet, 21 JS, 434 reguläre native Tests ohne Fehler, 8 PostgreSQL, zwei Mindestbestandsprüfungen, Materialmatrix-GUI erfolgreich. Separate Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Projekt- und freie Lagerzugänge prüfen vor neuer Buchung bzw. Spiegelung die eindeutige Preisquelle in Firmenwährung; Projekt-EK zusätzlich auf Artikel, Rabatt und gültige Umrechnung. Keine historische Neubewertung, keine Fremdwährungsumrechnung. 10 isolierte lokale Kandidatentests erfolgreich, zwei native Regressionen erweitert; vollständige Kandidaten-CI und Enterprise/GUI offen. Keine native Aggregation und keine revisionsübergreifende NTG-Abrechnung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_RECEIPT_COST_CURRENCY_19.0.5.178.227.md).


### 20.12.2026 – 19.0.5.178.228: Projekt-EK vor Bestellfreigabe und Versand
Ausgang `4d6bdd37fac217ceb042ad49751c61da129cdaf4`: Schnelltests 50641055593 / Community 50641055553 success; gelesene Logs: 1912 Python-Tests, 434 native Tests ohne Fehler, 8 PostgreSQL, vier reale ORM-Parallelszenarien, beide Mindestbestandsprüfungen und Matrix-GUI erfolgreich. Separate Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Gemeinsame operative Projekt-EK-Prüfung vor Freigabe/offenem Versand und Wareneingang, neun lokale isolierte Prüfungen bestanden (Ausgang: elf fehlgeschlagene Assertions/Subtests), native Regression erweitert; neue CI und Enterprise/GUI offen. Keine Preisänderung, keine historische oder produktive Datenänderung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_PURCHASE_COST_PREFLIGHT_19.0.5.178.228.md).

### 20.12.2026 – 19.0.5.178.229: technische Materialergänzung für mehrere Verteiler
Ausgang `03752e6f9f44afdba26b0a62385d9da7e697a169`: Schnelltests 50646514948 und Community 50646514976 success; gelesene Logs 1921 Python-Tests, 434 native Tests ohne Fehler, beide Mindestbestandsproben und Matrix-GUI PASS. Aggregation weiterhin 7 statt 3 und 2 statt 1. Neue operative Matrixaktion für explizit gewählte technische Verteilerentwürfe, neuen Materialartikel, Menge, positiven Netto-EK und Grund mit Kostenvorschau, vorhandener Audit-/CRUD-/Rollenlogik, Revisions- und Wiederholungsschutz. Vier lokale isolierte Tests erfolgreich, zwei native Regressionen ergänzt; neue CI, Odoo.sh und GUI offen. Kein historischer oder produktiver Datenzugriff. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_MULTI_ADD_19.0.5.178.229.md).


### 20.12.2026 – 19.0.5.178.230: operative Sammelergänzung repariert
Ausgang `dd50b3a956960e393c3eb0fbf25b9312b6d6b968`: Schnelltests 50653612525 success (1925 Python, 21 JS), Community 50653612549 failure (0 failed, 2 error(s) of 436 tests). Lokale Variable überschattet Odoo-Übersetzung in der neuen Sammelergänzungsaktion; operative Korrektur ohne Abschwächung der Prüfungen. Drei neue isolierte Regressionen: Ausgang 3 Errors, Kandidat 7/7 Tests erfolgreich; Syntaxprüfung bestanden. Native Kandidaten-CI und Enterprise/GUI offen, nachgelagerte Aggregationsproben im roten Ausgangslauf nicht erreicht. Keine historische oder produktive Datenänderung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_MULTI_ADD_FIX_19.0.5.178.230.md).

### 20.12.2026 – Community-GUI-Sammelergänzung (Modul 19.0.5.178.230 unverändert)
Ausgang `4692d017c1c9332b012019fa658922bdc6b64490`: Schnelltests 50658678603 und Community 50658678616 success; gelesene Logs 1928 Python, 436 native Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, 4 reale ORM-Parallelszenarien, beide Mindestbestandsproben und bisherige Matrix-GUI PASS. Aggregation weiterhin 7 statt 3 und 2 statt 1. Tatsächlicher bestehender CI-Browsertest um operative Sammelergänzung für zwei Entwurfsverteiler mit Preisvorschau, Abbrechen, Übernahme, sichtbaren Zellen und persistiertem Kosten-/Revisionsvergleich ergänzt. 8 lokale isolierte Assertionstests und Syntax des neuen Helfers bestanden; neue GUI/CI und Enterprise offen. Kein Modellcode geändert, keine historische/produktive Änderung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/LIVE_MATRIX_MULTI_ADD_GUI_2026-12-20.md).

### 20.12.2026 – 19.0.5.178.231: Sammelergänzung mit artikelgebundenem EK und Einheit
Ausgang `7d7eace84e75775beec6d53a471e583910bb9c1e`: Schnelltests 50666046705 und Community 50666046694 success; gelesene Logs 1928 Python, 21 JS, 436 native Odoo-Tests ohne Fehler, 8 PostgreSQL, 4 reale ORM-Parallelszenarien, beide Mindestbestandsproben und tatsächlicher GUI-Sammelergänzungsnachweis PASS (UV1=110 UV2=26 UV3=80; Angebot=180 aktuell=216). Aggregation weiterhin 7 statt 3 und 2 statt 1. Operativer Sammelergänzungsdialog zeigt Einheit, firmenspezifischen Standard-EK als prüfbaren Vorschlag und verwirft überholte EK bei Artikelwechsel; Vorschau und Aktion nutzen gemeinsame Artikel-/Einheitenprüfung. 14/14 isolierte Tests und Syntaxprüfungen bestanden; native/GUI-Kandidatenabnahme offen, GUI-PASS-Marker jetzt Pflicht. Keine historische oder produktive Änderung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_MULTI_ADD_PRICE_UNIT_19.0.5.178.231.md).


### 20.12.2026 – 19.0.5.178.232: Kostenvorschau der Sammelergänzung je Verteiler und Auftrag
Ausgang `61ef5f725727242939781625485a4751acf59a53`: Schnelltests [50672510095](https://github.com/spreyer-prog/sab-p/actions/runs/50672510095) und [Community 50672510098](https://github.com/spreyer-prog/sab-p/actions/runs/50672510098) abgeschlossen/success. Gelesene Logs: 1935 Python-Tests, 21 JS-Tests, 437 reguläre native Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, zwei Mindestbestandsproben PASS, tatsächliche Matrix-GUI einschließlich Sammelergänzung PASS. Native Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Neue operative Vorschau im Sammelergänzungsdialog auf Basis derselben Kostenberechnung wie die Auftragsmatrix: Angebots-/Technikreferenz, projizierter EK und Delta je Verteiler und Auftrag, nicht ausgewählte Verteiler unverändert; unbekannte EK bleiben unbekannt. 6 lokale isolierte Tests, Syntax von Kandidatenfragment und XML bestanden; native Regression erweitert, eine weitere ergänzt, Community-GUI-Prüfung erweitert. Kandidaten-CI und Enterprise noch offen. Keine historische oder produktive Änderung. Keine native Mehrfachaggregation, keine revisionsübergreifende Fakturierung. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_MULTI_ADD_PROJECTION_19.0.5.178.232.md).


### 20.12.2026 – 19.0.5.178.233: Kostenvorschau im tatsächlichen Onchange-Kontext
Ausgang `1d6a8c93ccc0f10b22ba33f963a3d772601bd62a`: Schnelltests [50679556125](https://github.com/spreyer-prog/sab-p/actions/runs/50679556125) success (1941 Python, 21 JS). [Community 50679556145](https://github.com/spreyer-prog/sab-p/actions/runs/50679556145) failure: 438 native Odoo-Tests ohne Fehler; beide Mindestbestandsproben PASS, vier echte ORM-Parallelszenarien PASS; GUI scheitert an fehlender Tabellenzeile Gesamt/Verbindlich der neuen Vorschau. Native Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Odoo-19-Quellcode zeigt NewId-Konvertierung von x2many im Onchange, die alte Prüfung verglich diese mit persistierten IDs. Vorschau verwendet jetzt _origin der expliziten Auswahl und ausschließlich den gespeicherten Wizard für Revisions-/Umfangsprüfung; Rechte und Buchungsaktion unverändert. 9 isolierte Tests des neuen Helfers lokal bestanden; native Pseudorecord-Regression und bestehender GUI-Test einschließlich Live-Mengenwechsel erweitert. Kandidaten-CI und Enterprise noch nicht nachgewiesen. Keine historische oder produktive Änderung. Keine native Mehrfachaggregation. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_MULTI_ADD_ONCHANGE_19.0.5.178.233.md).


### 20.12.2026 – 19.0.5.178.234: Kopfkonditionen und Dokumentstruktur bei Entwurfszusammenführung
Ausgang `2ed0be3f7ef23f2757193fff893d043677f94f31`: [Schnelltests 50684328026](https://github.com/spreyer-prog/sab-p/actions/runs/50684328026) und [Community 50684328010](https://github.com/spreyer-prog/sab-p/actions/runs/50684328010) success; gelesene Logs: 1950 Python-Tests, JS success, 438 native Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, vier reale ORM-Parallelszenarien, beide Mindestbestandsproben und echte Matrix-GUI mit korrigierter Live-Kostenvorschau PASS. Native Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. Operative vorhandene Lieferanten-Entwurfszusammenführung berücksichtigt jetzt Einkäufer, Priorität und Erinnerungseinstellungen; Entwürfe mit Abschnitten/Notizen separat, um keine Dokumentzuordnung zu verlieren. 5 isolierte Tests bestanden (Ausgang: 8 fehlgeschlagene Assertions/Subtests); lokale Syntax der Methoden und nativen Ergänzung bestanden. Bestehende native Lifecycle-Regression erweitert. Kandidaten-CI und Enterprise offen. Keine historische oder produktive Änderung. Keine native Projektmehrfachaggregation. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_DRAFT_MERGE_HEADER_SCOPE_19.0.5.178.234.md).

### 21.12.2026 – Nativer RFQ-Zusammenführungseinstieg (19.0.5.178.235)

Ausgang `e8fce54443b5f037d05e07bb44106acf773df5ed`: Schnelltests [50691155221](https://github.com/spreyer-prog/sab-p/actions/runs/50691155221) und Community [50691155223](https://github.com/spreyer-prog/sab-p/actions/runs/50691155223) success; gelesene Logs 1955 Python, 21 JS, 438 reguläre native Odoo-Tests ohne Fehler, 8 PostgreSQL, 4 reale ORM-Szenarien, beide Mindestbestandsproben und Matrix-GUI PASS. Aggregation weiterhin 7 statt 3 und 2 statt 1. Nativer Odoo-Einstieg action_merge verwendet für SAB-P jetzt die vorhandene abgesicherte Zusammenführung, gemischte Auswahlen abgewiesen, reine Standardauswahl delegiert an Odoo unter Kopfsperre. 6 isolierte Tests bestanden (Ausgang: 5 fehlgeschlagene Assertions/Subtests), native Lifecycle-Regression erweitert und Standard-RFQ-Test ergänzt; Kandidaten-CI und Enterprise offen. Keine historische oder produktive Änderung. Keine native Projektmehrfachaggregation. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_RFQ_MERGE_ENTRY_19.0.5.178.235.md).


### 21.12.2026 – Zusatzmaterial: persistierte Herkunft sichern (19.0.5.178.236)
Ausgang a89742e5c15c223b520b51f1786bc19aad458ffb: Schnelltests 50697535333 und Community 50697534444 success (1961 Python, 21 JS, 439 native Odoo-Tests, 8 PostgreSQL-Tests, 4 ORM-Parallelszenarien, beide Mindestbestandsszenarien und Matrix-GUI). Separate Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Bestehende Zusatzmaterialaktion prüft nun alle Materialidentitäten vor Änderung sowie nach Übernahme/Konsolidierung innerhalb des Savepoints; neue Ergebniszeile benötigt persistierte Zuordnung. Alte ungetrackte und neue getrackte Lagerzeilen werden nicht vermischt. Sechs isolierte Kandidatentests bestanden; Ausgang zehn fehlgeschlagene Assertions/Subtests; neue native Regression ergänzt, Kandidaten-CI noch offen. Keine historische oder produktive Datenänderung. Keine projektübergreifende Mehrfachaggregation oder verbindliche revisionsübergreifende Abrechnung. Odoo.sh-Zugang gesperrt, keine Enterprise-Abnahme. Details: docs/NATIVE_DRAFT_EXTRA_PROVENANCE_19.0.5.178.236.md.


### 21.12.2026 – Projektmaterialmatrix über mehrere Aufträge (19.0.5.178.237)
Lesende Gesamtübersicht sichtbarer bestätigter Aufträge einer Firma und Excel; bestehende Auftragsbearbeitung bleibt erhalten. Unvollständige Stücklisten und konkurrierende bestätigte Revisionen sperren Summierung. Lokale Umfangsprüfungen bestanden; native Kandidatenabnahme, Odoo.sh und GUI offen. Bestellaggregation nicht umgesetzt. Nachweis: `docs/PROJECT_MULTI_ORDER_MATERIAL_MATRIX_19.0.5.178.237.md`.


### 21.12.2026 – Projektmaterialmatrix: native Testauswertung und Excel-Nachweis (19.0.5.178.237)
Ausgang `b5e7b0c96f307ba96532e2a9070215a07e028770`: Schnelltests 50711156516 success, Community 50711156440 failure (1 failed, 0 errors of 442). Fehlerhafte XPath-Auswahl in getrennten Tabellencontainern lokal reproduziert. Native Regression korrigiert und um exakte HTML-Mengen, Kosten pro Verteiler und Gesamt sowie numerische XLSX-Zellen aller drei Blätter erweitert. 7 lokale Prüfungen des Assertion-Blocks mit synthetischem HTML/XLSX bestanden; keine lokale Odoo-Ausführung. Native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine Änderung der Modulversion oder des Geschäftscodes, keine historische oder produktive Änderung. Aggregation weiterhin nicht abgenommen; Ausgangslauf brach vor der getrennten Diagnose ab. [Nachweis](PROJECT_MULTI_ORDER_MATERIAL_MATRIX_CI_2026-12-21.md).


### 21.12.2026 – 19.0.5.178.238: vollständiger Matrixumfang auch bei genau einem Auftrag
Ausgang `775056b3bc5e4055be1c752682024cd24213c7c0`: Schnelltests [50724198207](https://github.com/spreyer-prog/sab-p/actions/runs/50724198207) und Community [50724198230](https://github.com/spreyer-prog/sab-p/actions/runs/50724198230) success; gelesene Logs 1974 Python-Tests, 442 reguläre native Tests ohne Fehler, 8 PostgreSQL-Tests, vier reale ORM-Parallelszenarien, beide Mindestbestandsproben und Matrix-GUI PASS. Separate Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Gemeinsame operative Vollständigkeitsprüfung bei bestätigter Auftragsmatrix, Export und projektweitem Ein-Auftrag-Einstieg. Unvollständige aktive Verteiler werden nicht als Gesamt-EK ausgegeben. 11 lokale isolierte Prüfungen der Kandidatenfragmente (4 Fehler beim bisherigen direkten Projekt-Routing), native synthetische Regression ergänzt; Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung, keine native Aggregation.
[Nachweis](MATERIAL_MATRIX_COMPLETE_SCOPE_19.0.5.178.238.md).


### 21.12.2026 – 19.0.5.178.239: vollständige Herkunft gemischter Projektbestellentwürfe

Ausgang `21ff40445de6c3a88335ffe7b230601924b26514`: Schnelltests 50731263483 und Community 50731263498 success; gelesene Logs 1979 Python, 21 JS, 443 reguläre native Tests ohne Fehler, 8 PostgreSQL, zwei Mindestbestandsproben und Matrix-GUI PASS. Separate Aggregationsdiagnosen 7 statt 3 und 2 statt 1. Neue Bestellentwürfe verwenden je Projekt die Nummer oder den individuellen Namensersatz; bisher ging ein Altprojekt ohne Nummer in gemischten Gruppen aus origin verloren. Sechs isolierte Kandidatenprüfungen erfolgreich; neue native Regression ergänzt, Kandidaten-CI und Enterprise offen. Keine historische oder produktive Datenänderung, keine native Aggregation. Nachweis: [NATIVE_RFQ_PROJECT_ORIGIN_19.0.5.178.239.md](NATIVE_RFQ_PROJECT_ORIGIN_19.0.5.178.239.md).


### 21.12.2026 – CI-Korrektur zu 19.0.5.178.239 (Testpaket)

Ausgang `d5cb0ae5f795952a35c04597d87b1aa11855761d`: Schnelltests [50738939796](https://github.com/spreyer-prog/sab-p/actions/runs/50738939796) failure (1985 Python-Tests, 6 Errors wegen fehlender Modellmethode im Testdouble; Syntax/JS erfolgreich); [Community 50738939791](https://github.com/spreyer-prog/sab-p/actions/runs/50738939791) success (444 reguläre native Tests, 8 PostgreSQL). Separate Aggregationsdiagnosen 7 statt 3 und 2 statt 1 weiterhin negativ. Testdouble bindet tatsächlichen Modellhelper, bisherige Assertions unverändert, zusätzliche gemischte Herkunftsregression. Lokal aus gelesenen Methodenausschnitten 6 Errors reproduziert, Kandidat 7/7 erfolgreich; Blob identisch. Keine Änderung der Geschäftslogik oder Modulversion, Kandidaten-CI und Enterprise/GUI offen, kein produktiver Zugriff. [Nachweis](NATIVE_RFQ_PROJECT_ORIGIN_CI_2026-12-21.md).


### 21.12.2026 – 19.0.5.178.240: Abrechnung beauftragter Nullmengen

Ausgang `53103386879073a56014a45b189d6631f782bc22`: Schnelltests [50746443974](https://github.com/spreyer-prog/sab-p/actions/runs/50746443974) success (1986 Python, 21 JS laut Joblogs). Für diesen Test-only-Commit kein eigener Community-Lauf; vorherige Community [50738939791](https://github.com/spreyer-prog/sab-p/actions/runs/50738939791) zum SHA d5cb0ae5f795952a35c04597d87b1aa11855761d: 444 reguläre native Tests, 8 PostgreSQL, separate Aggregationsproben 7 statt 3 und 2 statt 1. Neue operative Buchungssperre für aktuelle normale Rechnungspositionen mit vertraglicher Nullmenge bei Bestellungen mit NTG-Prüfung, auch nach deren Erledigung. 10 isolierte lokale Methodenausschnitt-Prüfungen mit synthetischen Testobjekten bestanden (5 Fehler im Ausgang). Native bestehende Buchungsregression und Schnelltests erweitert; Kandidaten-CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine native Bestellaggregation und keine vollständige revisionsübergreifende Abrechnung. [Paketnachweis](NATIVE_NTG_ZERO_CONTRACT_QUANTITY_19.0.5.178.240.md).

### 21.12.2026 – 19.0.5.178.241: exakte Mengenobergrenze bei NTG-Rechnungen und -Gutschriften

Ausgang `ac3ff9b8e42da4a0a45c749a21aa9a754ca5ef31`: Schnelltests 50755823860 und Community 50755823877 success; 1990 Python, 21 JS, 444 reguläre Odoo-Tests, 8 PostgreSQL, 4 ORM-Szenarien, beide Mindestbestandsproben und Community-Matrix-GUI bestanden. Separate Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Neue Buchungssperre für Mengenüberschreitungen unterhalb der UoM-Rundung; positive kleine Vertragspositionen werden nicht mehr übersprungen. 13 isolierte Methodenausschnitt-Prüfungen mit synthetischen Testdoppeln erfolgreich (Ausgang 8 Fehler). Sechs reguläre Schnelltestmethoden und bestehende native Buchungsregression erweitert, neue CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung. Keine native Bestellaggregation oder vollständige revisionsübergreifende Abrechnung. [Paketnachweis](NATIVE_NTG_EXACT_QUANTITY_CEILING_19.0.5.178.241.md).


### 21.12.2026 – CI-Korrektur zu 19.0.5.178.241 (Testpaket)

Ausgang `7b6a6852391c7655d2757d3320466f1cb4292916`: Schnelltests 50764675785 failure (1996 Python, 7 Errors: fehlender Originalhelper im AST-Testkontext), JS success; Community 50764675674 success (444 native Tests, 8 PostgreSQL, 4 ORM-Szenarien, 2 Mindestbestandsproben und Matrix-GUI). Separate Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Gutschriftentests binden tatsächlichen _quantity_exceeds-Helper; zwei zusätzliche Regressionen zu Pack- und Batchmengen unter UoM-Rundung. Lokal Ausgang 7 Errors reproduziert, Kandidat 16/16; bei Rücktausch auf alten gerundeten Vergleich beide neuen Tests negativ. Keine operative Codeänderung, Modulversion unverändert, Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung. [Nachweis](NATIVE_NTG_REFUND_TEST_CI_2026-12-21.md).


### 21.12.2026 – Mischbestellung: zusätzlicher nativer Abnahmetest (Testpaket, Modul unverändert)

Ausgang `411f6ce5d3de238c05d14a7426b190aa4a008706`: Schnelltests 50774882787 success, Python-Joblog 1998 Tests. Bestehende synthetische Mischbestellung (2 Projekt + 5 Lager) prüft nun persistente exakte Mengen/Snapshots, Teil-/Restzugang und freie Retoure; separate streng ausgewertete Zielprobe verlangt eine native Zeile nach kompatibler Entwurfszusammenführung. 20 isolierte lokale Tests bestanden (7 Snapshot- und 13 Logauswertungs-Tests); nativer Ausschnitt Syntax bestanden, Kandidaten-CI und Enterprise/GUI offen. Keine operative Aggregation, keine historische oder produktive Datenänderung. [Nachweis](NATIVE_MIXED_AGGREGATION_EVIDENCE_2026-12-21.md).


### 21.12.2026 – 19.0.5.178.242: Wareneingang an aktuelle Konditionen und Materialzuordnungen binden

Ausgang `eba5c2388c25cf90befb08c77769813d2dab3e71`: Schnelltests 50786471241 und Community 50786471388 success; gelesene Logs 2008 Python, 21 JS, 444 reguläre native Tests, 8 PostgreSQL, zwei Mindestbestandsproben. Separate Aggregationsproben 7 statt 3, projektübergreifend 2 statt 1 sowie Mischbestellung 2 statt 1. Der operative Wareneingangssnapshot enthält nun einen Fingerabdruck der aktuellen Konditionen und persistenten Materialzuordnungen; veraltete Dialoge bei Ansichtswechsel/Wiederherstellen/Buchung abgewiesen. 5 isolierte lokale Tests bestanden, bestehende native Teil-/Restzugangsregression erweitert, Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Änderung und keine native Aggregation. [Nachweis](docs/NATIVE_RECEIPT_COMMERCIAL_SNAPSHOT_19.0.5.178.242.md)


### 21.12.2026 – 19.0.5.178.243: unveränderlicher serverseitiger Wareneingangs-Prüfstand

Ausgang `65ee5fa3fa1ff0c52b9e239d966ad73ecbb90ac6`: Schnelltests 50795519455 und Community 50795519440 success; gelesene Logs 2013 Python, 444 reguläre native Tests, 8 PostgreSQL, 4 reale ORM-Parallelfälle, 2 Mindestbestandsproben. Separate Aggregationsproben 7 statt 3, 2 statt 1 und Mischbestellung 2 statt 1. Snapshot, Materialidentität und Dialogmitgliedschaft sind nun ausschließlich serverseitig erzeugbar und nicht über ORM/RPC umschreibbar; reguläre Lieferscheindaten und Liefermengen bleiben editierbar. 10 isolierte Guard-Tests lokal bestanden, native Teil-/Restzugangsregression erweitert; Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Änderung und keine native Aggregation. [Nachweis](NATIVE_RECEIPT_REVIEW_GUARD_19.0.5.178.243.md)

### 21.12.2026 – Native CI-Korrektur zu 19.0.5.178.243 (Testpaket)

Ausgang `cb427f73c77773ac5d9e0697d0b57b50efe35a68`: Schnelltests 50805842997 success (2024 Python, 21 JS laut Joblogs), Community 50805842962 failure (0 Failures, 5 Errors von 444 nativen Tests). Zwei alte Manipulationsproben erzeugen geschlossene Dialogzeilen direkt, drei Verpackungs-/Rollenproben ändern die Einheit direkt; alle werden nun bereits vom neuen serverseitigen Guard erwartungsgemäß abgewiesen. Die Tests verlangen diese frühere Ablehnung und prüfen unverändert die unabhängige Buchungssperre mittels eng begrenzter Test-Injektion, die vor dem Buchungsaufruf endet. Keine Änderung der operativen Geschäftslogik, keine Abschwächung der Sperre oder Testauswahl. Acht isolierte Guard-Prüfungen lokal erfolgreich, Git-Blob des Guards identisch; Syntax der neuen Testfragmente bestanden. Native Kandidaten-CI und Enterprise/GUI offen. Aggregation weiterhin nicht umgesetzt; separate Diagnosen im fehlgeschlagenen Lauf nicht erreicht. Keine historische oder produktive Datenänderung. [Nachweis](NATIVE_RECEIPT_REVIEW_GUARD_CI_2026-12-21.md).


### 21.12.2026 – 19.0.5.178.245: verteilerbezogene Fertigproduktauswahl im Lieferentwurf

Ausgang `32d31beddfb1ff2b07a2e206abf2e14c730e1032`: Schnelltests [50828257804](https://github.com/spreyer-prog/sab-p/actions/runs/50828257804) und Community [50828257844](https://github.com/spreyer-prog/sab-p/actions/runs/50828257844) completed/success; gelesene Logs: 2037 Python, 21 JS, 444 reguläre native Tests, 8 PostgreSQL, zwei Mindestbestandsproben sowie Community-Matrix-GUI PASS. Drei getrennte Aggregationsproben weiter negativ (7 statt 3, 2 statt 1, Mischbestellung 2 statt 1). Die operative Auswahl im Kundenlieferentwurf verwendet jetzt verteilerbezogene zulässige Fertigprodukte einschließlich Stückeinheit, Ausschluss der tatsächlichen Materialartikel/Gehäuse und bereits durch nicht stornierte Lieferbewegungen festgelegter Produktidentität. Fehlende/ungültige Produktzuordnung wird angezeigt; Mengenbearbeitung nur bei gültiger Auswahl. Bestehende verbindliche Serverprüfung und Buchungslogik unverändert. 13 lokale isolierte Prüfungen der Kandidatenmethoden bestanden, native bestehende Regression erweitert; neue CI und Enterprise-/GUI-Abnahme offen. Keine historische oder produktive Datenänderung, keine native Aggregation. [Nachweis](CABINET_FINISHED_PRODUCT_SELECTION_19.0.5.178.245.md)

### 21.12.2026 – 19.0.5.178.246: aktuelle Auslieferungsroute im Kundenlieferentwurf

Ausgang `627d7e863942ac4e50c0ea061efef668677102ed`: Schnelltests [50840367842](https://github.com/spreyer-prog/sab-p/actions/runs/50840367842) und Community [50840367855](https://github.com/spreyer-prog/sab-p/actions/runs/50840367855) completed/success; gelesene Logs: 2050 Python, 21 JS, 444 native Tests, 8 PostgreSQL, 4 reale ORM-Fälle, 2 Mindestbestandsproben und Community-Matrix-GUI erfolgreich. Drei separate Aggregationsproben weiter negativ (7 statt 3, 2 statt 1, Mischbestellung 2 statt 1). Gemeinsame operative Prüfung offener Kundenlieferentwürfe sperrt jetzt auch nicht mehr zulässige Lager-/Kundenroute, Material-/Gehäuseidentität und fremde Bewegungsketten vor Druck und erneuter Reservierung. Historische Belege und Rücknahmen bleiben im vorhandenen Pfad. 11 isolierte Prüfungen bestanden, 14 fehlgeschlagene Assertions/Subtests am Ausgangscode; native Regression erweitert, Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung, keine native Aggregation. [Nachweis](CABINET_DRAFT_ROUTE_REVIEW_19.0.5.178.246.md).


### 21.12.2026 – 19.0.5.178.246: Korrektur der isolierten Lieferentwurf-Regression

Ausgang `5cf819d2845c5fe9240d2e529bb09a113336d194`: Schnelltests 50852079096 sieben Errors bei 2061 Tests (veraltete Fixture, Integer statt Lieferadressdatensatz); Community 50852079077 success, 444 native Tests, 8 PostgreSQL, 4 reale ORM-Parallelfälle, 2 Mindestbestandsproben und Community-Matrix-GUI PASS. Drei separate Aggregationsproben weiterhin negativ. Lokale Übernahme der bestehenden neun Tests und tatsächlichen Modellmethoden: 7 Errors reproduziert, nach Fixture-Anpassung 9/9 bestanden; Geschäftslogik und Version unverändert. Neue CI, Odoo.sh/GUI-Abnahme offen. Keine historische oder produktive Datenänderung. [Nachweis](CABINET_DRAFT_ROUTE_REVIEW_CI_2026-12-21.md).


### 21.12.2026 – Native GUI-Historienprüfung (Modul 19.0.5.178.246 unverändert)

Ausgang `b9fb9eb3534c4d68e39f8fcefac6dfb38866fbc2`: Schnelltests 50862948866 success (2.061 Python, 21 JavaScript). Bestehender isolierter Community-Browserlauf um native Historienabnahme für synthetisches Projekt und Auftrag erweitert: eingeklappt, keine rechte Chatter-Spalte, tatsächliche interne Notiz und native Nachrichtenbuttons beim Öffnen, danach Einklappen. Lokaler Chromium-Helfer positiv und Negativkontrolle erfolgreich; neue echte GUI noch nicht ausgeführt, keine Enterprise-Abnahme. Kein Modellcode geändert; Aggregation weiter offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/LIVE_FORM_HISTORY_GUI_2026-12-21.md).
