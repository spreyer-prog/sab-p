# SAB-P Suite – Leitfaden / Entwicklungsstand

## 1. Verbindliche Kernarchitektur

Die SAB-P Suite bildet den vereinbarten Gesamtprozess ab:

**Projekt → Angebot → Kalkulationsartikel → Kalkulationspositionen → SAB-Produkt → Lieferantenartikel → Lieferant/DATANORM → Stückliste → Einkauf/Lager → Fertigung → Dokumentation/Zeiten → Nachkalkulation → Kundenportal**

Zusätzlich gehören verbindlich zur V1:

- **Mitarbeiter-App / mobile Mitarbeiteroberfläche** für Fertigung, Montage und Service,
- **Kundenportal / Kunden-App** für ausdrücklich freigegebene Projektinformationen,
- **vollständige deutschsprachige Bedienungs- und Systemdokumentation**.

`main` bleibt bis zur vollständigen Abnahme stabil. Die Gesamtentwicklung erfolgt auf `agent/leitfaden-gesamtstand`.

---

## 2. Aktueller technischer Meilenstein

**Entwicklungspaket vom 14.12.2026: `19.0.5.178.82` (native Kandidatenabnahme offen).** Verbindlicher Ablauf: **Angebot → Technik bearbeitet und gibt frei → Einkauf bearbeitet und optimiert → Bestellung.** Der Einkauf darf Produkte, Mengen und Zuordnungen kontrolliert ändern; daraus entsteht keine pauschale zweite Technikfreigabe. Die erste Technikfreigabe und die gesonderten Bestell-/Artikelampelfreigaben bleiben erhalten.

Version `19.0.5.178.2` verschiebt die Kalkulationsüberschrift aus der seitlichen Group oberhalb der Tabelle und erhält das Schaltschrankwidget sowie den Projektpositionen-Panel. Die dynamische Gesamtstücklistenmatrix und echte Bestellaggregation bleiben priorisiert offen. Siehe [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.177.3` sperrt doppelte Bedarfsidentitäten bei der nativen Bestellpositionsanlage, auch bei effektiven Kontextdefaults und einem fehlenden Rücklink auf eine bereits aktive Bestellposition. Keine Änderung von Mengen, historischen Links oder Bestandswerten; vollständige Paralleltransaktionen und projektübergreifende Mindestbestandsauffüllung bleiben offen. Siehe [Bedarfsidentität](docs/NATIVE_PURCHASE_REQUIREMENT_IDENTITY_19.0.5.177.3.md).

Version `19.0.5.177.2` prüft bei der tatsächlichen nativen Bestellvorschlagserzeugung die aktive Einkaufsfirma gegen sämtliche ausgewählten Kundenaufträge und weist fremde Firmenvorgaben ab. Mehrere Projekte derselben Firma bleiben gemeinsam bestellbar. Die native Bestellung erhält die Firmen-ID ausdrücklich. Keine Änderung der Mengenlogik oder historischen Buchungen. Siehe [Firmenabgrenzung](docs/NATIVE_PURCHASE_COMPANY_SCOPE_19.0.5.177.2.md).

Version `19.0.5.177.1` begrenzt die Projektzuordnung mehrerer Bewegungen desselben Wareneingangs auf den einmalig ermittelten Restbedarf; vorhandene Listen und Lager-/Bestellbuchungen bleiben unverändert. Zwei neue native Regressionen und sechs isolierte Prüfungen. Die beiden getrennten Mindestbestands-Solltests der Ausgangs-SHA reproduzieren in echtem Odoo 20 statt 15 Stück; diese Mengenlogik bleibt offen. Siehe [Projektzuordnung mehrerer Bewegungen](docs/RECEIPT_ASSIGNMENT_MULTI_MOVE_19.0.5.177.1.md).

Version `19.0.5.177.0` verbindet den historischen Bestellpositionsabgleich mit echten Odoo-Lagerbewegungen. Ein privater, rein lesender Adapter ermittelt tatsächliche Zugänge, Rückgaben einschließlich Retouren ohne Bestellpositionslink, stornierte Rückstände und offene Ersatzbewegungen in der Produktreferenzeinheit. Fehlende Sichtbarkeit, widersprüchliche Empfangsmengen, nicht unterstützte Routen und datierte Buchhaltungskontexte werden abgewiesen. 25 neue isolierte Prüfungen und neun echte Odoo-Regressionen sichern den Adapter; die vollständige lokale Upgrade-Auswahl umfasst 248 fehlerfreie Tests. Die operative gemeinsame Mindestbestandsauffüllung bleibt offen. Siehe [Nativer Bestellpositionsabgleich](docs/MINIMUM_STOCK_BOUND_RECEIPT_ADAPTER_19.0.5.177.0.md).

Version `19.0.5.176.0` korrigiert die tatsächliche Lageranbindung bei abweichenden Bestell-Verpackungseinheiten: Wareneingang, Retoure, Reservierung, Kommissionierung und Projektzuordnungsliste verwenden die Bedarfseinheit; Netto-EK werden passend umgerechnet. Fremde Artikel und unpassende Referenzeinheiten werden abgewiesen. Sechs echte Odoo-Regressionen reproduzieren den Fehler gegen den Ausgangsstand. Historische Buchungen bleiben unverändert; gemeinsame Mindestbestandsauffüllung bleibt als nächste operative Integration offen. Siehe [Operative Lageranbindung](docs/STOCK_UOM_BRIDGE_19.0.5.176.0.md).

Version `19.0.5.161.0` öffnet nach der Nachfrage im Einkauf sofort die tatsächliche Lieferantenliste für den ersten Artikel ohne Zuordnung. Der Artikelname steht im Dialogtitel; weitere offene Artikel sind über einen eigenen Button erreichbar. Abbrechen lässt die Zuordnungstabelle bedienbar. Die Auswahl wird zunächst nur in der betreffenden Dialogzeile vorgemerkt; Stammzuordnung und anschließender Kostenvergleich benötigen weiterhin die ausdrückliche Übernahme. Die unabhängig ergänzte Mindestbestandsplanung bis `19.0.5.160.0` bleibt erhalten. Siehe [Lieferantenzuordnung im Einkauf](docs/LIEFERANTENZUORDNUNG_IM_EINKAUF_2026-12-09.md).

Version `19.0.5.157.1` vereinfacht Schrankköpfe im Schaltplan-Angebot auf LV-Position und Namen, erhält die manuelle LV-Referenz beim Speichern und kennzeichnet Eingaben hellgrau sowie Schrankabschlusszeilen durchgehend grau. Beim Zusammenfassen erklären konkrete Hinweise fehlende, noch nicht technisch freigegebene oder bereits zusammengefasste Einzelstücklisten. Fehlende Lieferanten werden im Einkauf nach ausdrücklicher Nachfrage direkt bei den bereits ausgewählten Artikeln zugeordnet; anschließend folgt der bestehende Lieferanten-/Kostenvergleich. Die Patchversion korrigiert die Hinweisbox und eine doppelte veraltete Reportdefinition, die Modulupdates blockierte; die endgültige Druckvorlage bleibt identisch. Der erwartete Eindeutigkeitsfehler im Versandaufnahme-Negativtest wird gezielt geprüft, ohne eine rote SQL-Fehlermeldung zu erzeugen; Ausnahmeart und Datenbankregel werden ausdrücklich geprüft. Keine automatische Technikfreigabe, Bestellung oder Datenmigration. Siehe [Schrankzeilen und Auswahlführung](docs/SCHALTPLAN_SCHRANKZEILEN_2026-12-09.md) und [Lieferantenzuordnung im Einkauf](docs/LIEFERANTENZUORDNUNG_IM_EINKAUF_2026-12-09.md).

Das Paket ergänzt unveränderliche Technik-Positionssnapshots, Kostenvergleiche zu Angebot und Technikstand sowie zur aktuellen Bearbeitung, Projekt-/Schranksummen ohne doppelte Beschaffungskopien, technische Änderungsprotokolle und sofortige Disposition geänderter Materialanforderungen. Native Bestellwege werden gegen gleichzeitige Materialänderungen gesperrt. Details, Prüfungen und offene Abnahme: [Materialworkflow 19.0.5.118.0](docs/MATERIAL_WORKFLOW_19.0.5.118.0.md).

Version `19.0.5.119.0` korrigiert den Bestellweg der neuen Artikelübersicht und des allgemeinen Bestelleinstiegs für neue Beschaffungspakete auf native Odoo-Bestellungen. Außerdem werden die Odoo-19-Testfehler aus dem übergebenen Buildprotokoll sowie schrankbezogene Kostenreferenzen in der Lieferantenauswahl behandelt. Diagnose, Nachweisgrenzen und nächste Abnahme: [Materialworkflow-Korrektur 19.0.5.119.0](docs/MATERIAL_WORKFLOW_FIX_19.0.5.119.0.md).

Version `19.0.5.120.0` ergänzt die schreibgeschützte Artikel-Ampel einschließlich gelber Höchstmenge in technischen Stücklisten, beiden Gesamtmaterialansichten und der Lieferantenauswahl. Der vollständige separate Ampel-Freigabeworkflow bleibt offen; siehe [Ampel-Sichtbarkeit und Abnahme](docs/MATERIAL_SIGNAL_VISIBILITY_19.0.5.120.0.md).

Version `19.0.5.121.0` härtet den serverseitigen Schreibschutz der reinen Bestellfreigaberolle gegen manipulierbare Kontextvorgaben und unzulässige Bestell-/Positionszuordnungen. Die Artikel-Ampelfreigabe bleibt separat offen; siehe [Freigabe-Schreibschutz](docs/PURCHASE_APPROVER_SCOPE_19.0.5.121.0.md).

Version `19.0.5.122.0` ergänzt die systemseitige, monotone Ampel-Regelrevision am Produktstamm und schließt die Lücke in der Community-Testauswahl für die native Einkaufsbrücke. Noch kein verbindlicher Ampel-Bestellschutz; siehe [Regelrevision](docs/PURCHASE_SIGNAL_RULE_REVISION_19.0.5.122.0.md).

Version `19.0.5.123.0` ergänzt die systemseitige Positionsrevision für explizite Änderungen am nativen Bestellpositions-Geltungsbereich. Kein aktiver Gelb-/Rot-Bestellschutz; siehe [Positionsrevision](docs/PURCHASE_SIGNAL_LINE_REVISION_19.0.5.123.0.md).

Version `19.0.5.124.0` ergänzt den serverseitigen Freigabe-Geltungsbereich der nativen Bestellposition einschließlich Einheitenumrechnung. Noch kein aktiver Gelb-/Rot-Bestellschutz; siehe [Geltungsbereich](docs/PURCHASE_SIGNAL_SCOPE_19.0.5.124.0.md).

Version `19.0.5.125.0` ergänzt die monotone Bestellrevision bei expliziten Firmenwechseln. Die Einbindung in den Freigabeschlüssel, gemeinsame Sperrordnung und verbindliche Bestellprüfung bleiben offen; siehe [Bestellrevision](docs/PURCHASE_SIGNAL_ORDER_REVISION_19.0.5.125.0.md).

Version `19.0.5.126.0` ergänzt die monotone Mengeneinheitenrevision und die lesbare Revisionskette einschließlich übergeordneter Referenzeinheiten. Einbindung in den Freigabeschlüssel, gemeinsame Sperrung und Bestellschutz bleiben offen; siehe [Mengeneinheitenrevision](docs/PURCHASE_SIGNAL_UOM_REVISION_19.0.5.126.0.md).

Version `19.0.5.127.0` verbindet alle bisher implementierten Revisionen im versionierten Freigabeschlüssel v2 einschließlich beider vollständigen Mengeneinheitenketten. Gemeinsame Sperrung, persistente Entscheidungen und Bestellschutz bleiben offen; siehe [Freigabeschlüssel v2](docs/PURCHASE_SIGNAL_KEY_V2_19.0.5.127.0.md).

Version `19.0.5.128.0` ergänzt die private gesperrte Ermittlung des Artikelfreigabe-Geltungsbereichs für ausgewählte Bestellpositionen. Persistente Entscheidungen, vollständige Bestellmitgliedschaft und verbindliche Bestell-/Versandprüfung bleiben offen; siehe [Geltungsbereichssperre](docs/PURCHASE_SIGNAL_LOCKING_19.0.5.128.0.md).

Es wird in vollständigen fachlichen Paketen gearbeitet und erst nach lokalen Prüfungen gebündelt auf den Entwicklungsbranch gepusht. Die stündlich eingerichtete Fortsetzung ist keine garantierte ununterbrochene Laufzeit. Keine Änderungen an `main`, keine Produktivdatenbank und kein automatischer Merge.

Isolierte Python-/JavaScript-Tests und ein Odoo-Modulimport ersetzen keinen Registryaufbau, kein Datenbankupgrade und keine Odoo-Integrationstests. Der echte Odoo.sh-Nachweis für jeden neuen Paketcommit bleibt erforderlich und wird separat in `docs/BUILD_STATUS.md` geführt. Bis dahin wird der Stand nicht als produktiv abgenommen bezeichnet.

---

## 3. Bereits umgesetzt

### 3.1 Projekt / Angebot

- automatische, konfigurierbare SAB-P Projektnummern,
- automatische Angebotsnummern je Projekt,
- SAB-P Projektübersicht,
- Angebote und Angebotsrevisionen,
- Projektstatus, Klassifikationen, Kommission, Liefertermin und Wiedervorlage.

Version `19.0.5.130.0` ergänzt den Antragsdialog an der nativen Bestellung und die rollen- und firmenbezogene, schreibgeschützte Entscheidungsliste. Benachrichtigung, Bestellmitgliedschaft und verbindliche Bestell-/Versandsperren bleiben offen; siehe [Freigabeoberfläche](docs/PURCHASE_SIGNAL_UI_19.0.5.130.0.md).

### 3.2 Kalkulationsartikel / Produkte / Einkaufspreise

- Kalkulationsartikel mit Suchbegriffen,
- mehrere Produktpositionen je Kalkulationsartikel,
- Produktfaktoren für Mechanik, Verdrahtung, Prüfung und Platz,
- SAB-Produkte mit absoluten Platzeinheiten und absoluten Zeiten,
- Herstellerbezug und Lieferanten/Lieferantenartikel,
- bevorzugte bzw. günstigste aktive Bezugsquelle,
- Einkaufspreis-/Rabattlogik,
- kalkulationswirksamer Netto-EK,
- historische Angebotssnapshots,
- Produktpreis kann als Lieferantenartikelpreis, Fixpreis oder Baugruppe aus mehreren Lieferantenartikeln ermittelt werden.

### 3.3 DATANORM 5

- Import realer DATANORM-5-Dateien,
- direkter `.001`-Upload und Lieferanten-ZIP,
- ABB-ZIP-Auswahl,
- Herstellerartikelnummer, Text, Typ, EAN, Einheit und DATANORM-Preis,
- wiederholbarer Aktualisierungsimport,
- technische SAB-P Werte werden nicht überschrieben,
- vorhandener EK bleibt erhalten; fehlt ein EK, kann der Listenpreis als Fallback dienen.

### 3.4 Verbindliche Angebotsfreigabe vor Auftragsannahme

- neuer Workflowstatus **In Bearbeitung / Zum Verschicken freigegeben**,
- eigener Button **Angebot zum Verschicken freigeben**,
- LV-Positionen werden erst mit dieser Freigabe projektweit festgeschrieben,
- Senden und PDF-Ausgabe eines SAB-P Angebots setzen die Freigabe voraus,
- ein freigegebenes Angebot ist einschließlich Kalkulation und kaufmännischer Positionen gesperrt,
- Änderungen erfolgen über eine neue, wieder bearbeitbare Angebotsrevision,
- der bisherige Odoo-Button **Bestätigen** heißt in der SAB-P Bedienoberfläche **Auftrag erhalten**,
- erst **Auftrag erhalten** setzt das Projekt auf Auftrag gewonnen und startet den eigentlichen Auftragsprozess,
- vorhandene gesendete bzw. bestätigte Altangebote werden beim Upgrade als freigegeben übernommen.

### 3.5 LV-/NTG- und Bauteilregeln

- ein zuvor freigegebenes LV-Angebot ist zwingende Grundlage für projektweite NTG-Zuordnungen,
- ohne freigegebenes LV-Angebot entstehen keine automatischen NTG-Positionen,
- einzeln ergänzte neue Positionen erhalten nach vorhandener LV-Grundlage fortlaufende NTG-Nummern,
- ein vollständiges Bauteil ist genau eine kaufmännische LV-/NTG-Position,
- alle Unterpositionen eines Bauteils übernehmen ausschließlich die Position des Bauteils,
- beim vollständigen Übernehmen eines Bauteils entstehen keine separaten NTG-Nummern für dessen Unterpositionen,
- dasselbe Bauteil wird in der rechten Projektpositionsliste nur einmal angezeigt,
- unter dem Bauteil werden alle Angebotsnummern aufgeführt, in denen es verwendet wird,
- nicht freigegebene Bauteile aus anderen Angebotsentwürfen werden nicht als projektweit feste Position angeboten,
- PDF und Kundenportal enthalten eine vollständige sichtbare Leerzeile vor und nach jedem Bauteilblock.

### 3.6 Stückliste → Einkauf / Lager

- die technische Stücklistenfreigabe ist der Projektleitung vorbehalten,
- eine freigegebene Gesamtstückliste wird automatisch in den Einkaufsarbeitsplatz übergeben,
- neuer Menübereich **Einkauf / Lager** mit **Neue Stücklisten** und **Beschaffungs-Dashboard**,
- Dashboard nach Projekt und Beschaffungsstatus,
- automatische Erzeugung der projektweiten Einkaufsbedarfe,
- automatische Prüfung und Reservierung des verfügbaren Lagerbestands,
- je Position sichtbarer Bedarf, Lagerbestand, Lagerwert, Projektreservierung, Fehlbestand, Lieferant und Bestellstatus,
- automatisch ermittelte Bestellvorschlagsmenge aus dem **realen Projektfehlbestand**; Lieferanten-Mindestbestellmengen und Verpackungseinheiten werden **nur als Hinweise** angezeigt und erhöhen die Projektbestellmenge nicht ungefragt; eine separate Mindestbestandsauffüllung erfolgt nur nach ausdrücklicher Auswahl,
- vom Einkauf bearbeitbares Feld **Jetzt bestellen**; Wert `0` schließt die Position aus der aktuellen Bestellung aus,
- ausgewählte Positionen werden lieferantenweise zu echten SAB-P Bestellvorschlägen zusammengefasst,
- die erzeugten Entwürfe erscheinen im offenen Bestellbereich und durchlaufen anschließend Bestellfreigabe, Versand und Wareneingang,
- technische Projektleitung erhält dadurch keine Einkaufsrechte; die automatische Übergabe läuft serverseitig, während Bearbeitung und Bestellung rollenbasiert bleiben,
- vorhandene freigegebene Gesamtstücklisten werden beim Upgrade in den neuen Einkaufsarbeitsplatz übernommen.

### 3.7 Artikel-Ampel – Grundstufe

- eindeutige Einfachauswahl **Grün / Gelb / Rot** am Artikel,
- Standardwert neuer und bestehender Artikel ist Grün,
- bei Gelb wird die Höchstmenge je Bestellposition eingeblendet,
- Gelb ohne Höchstmenge größer `0` ist technisch unzulässig,
- Ampel und Höchstmenge bleiben bei DATANORM- und Preisimporten erhalten.

### 3.8 bis 3.17 Weitere bestehende V1-Bereiche

Die bereits umgesetzten Bereiche Angebotskalkulation, Stückliste, Einkauf/Lager, Fertigung, Dokumente, Zeit/Service/Montage, Nachkalkulation/Reporting, Mitarbeiteroberfläche, Kundenportal, Kundenstatus, Tests/Härtung und Dokumentation bleiben verbindlicher Bestandteil des Gesamtstands.

---

Version `19.0.5.129.0` ergänzt private persistente Artikelanträge und einmalige rollen- und revisionsgebundene Entscheidungen. Operative UI und verbindlicher Bestellschutz bleiben offen; siehe [Antragsmodell](docs/PURCHASE_SIGNAL_REQUEST_19.0.5.129.0.md).

Version `19.0.5.131.0` ergänzt firmenbezogene interne E-Mail-Aufträge bei Antragstellung. Gelb an Einkaufsleitung und Geschäftsführung zur Entscheidung; Rot an Geschäftsführung zur Entscheidung und Einkaufsleitung zur Information. Benutzerrollen, Firmenzuordnung und Benutzer-E-Mail bestimmen die Empfänger. Zustellung, Empfängerkonfiguration in der Praxis und verbindliche Bestell-/Versandsperren bleiben offen; siehe [Benachrichtigung](docs/PURCHASE_SIGNAL_NOTIFICATION_19.0.5.131.0.md).

## 4. Verbindlich vorgemerkt: vollständiger Artikel-Ampel-Freigabeworkflow

Für **jedes SAB-Produkt / jeden bestellbaren Artikel** wird die bereits angelegte Einkaufsampel im tatsächlichen Bestellprozess vollständig erzwungen.

### Grün – Standardartikel

- Der Artikel darf ohne besondere Mengenbegrenzung über den normalen Einkaufsprozess bestellt werden.
- Keine zusätzliche Begründung oder Ampelfreigabe erforderlich.

### Gelb – mengenbegrenzter Artikel

- Bis einschließlich der hinterlegten Höchstmenge kann der Artikel über den normalen Einkaufsprozess bestellt werden.
- Wird die Höchstmenge überschritten, öffnet sich zwingend ein Eingabefenster mit **Begründung als Pflichtfeld**.
- Ohne Begründung kann die Bestellung nicht weitergeführt werden.
- Die Freigabeanforderung wird an die berechtigten Freigeber gestellt. **Einkaufsleiter oder Geschäftsführung** können die Überschreitung freigeben.
- Eine Ablehnung sperrt die Bestellung in der beantragten Menge; für einen neuen Versuch ist eine neue bzw. geänderte Anforderung erforderlich.
- Antragsteller, Artikel, normale Höchstmenge, beantragte Menge, Überschreitung, Begründung, Projekt/Bestellbezug, Zeitpunkt, Entscheidung und Freigebender werden nachvollziehbar gespeichert.
- Die Mengenprüfung muss im tatsächlichen Bestell-/Freigabeprozess technisch erzwungen werden und darf nicht nur ein Hinweis sein.

### Rot – freigabepflichtiger Artikel

- Der Artikel darf unabhängig von der Menge nicht ohne ausdrückliche Begründung bestellt werden.
- Ohne Begründung kann der Vorgang nicht weitergeführt werden.
- Anschließend wird eine Freigabeanforderung an die **Geschäftsführung** gesendet; der **Einkaufsleiter** wird zusätzlich informiert.
- Die Bestellung darf erst nach dokumentierter Freigabe durch einen dafür berechtigten Freigeber fortgesetzt werden.
- Begründung, Antragsteller, Artikel, Menge, Projekt/Bestellbezug, Zeitpunkt, Freigabeentscheidung und Freigebender müssen nachvollziehbar gespeichert werden.

---

Version `19.0.5.132.0` korrigiert die vier Odoo.sh-ORM-Warnungen der Artikelampel-Anzeige durch explizite Abhängigkeiten über die tatsächlichen Material- und Artikelrelationen. Siehe [Ampel-Abhängigkeiten](docs/MATERIAL_SIGNAL_DEPENDENCIES_19.0.5.132.0.md). Die verbindliche Bestell-/Versandsperre bleibt offen.

Version `19.0.5.133.0` ergänzt die private, revisionsgebundene Sammelprüfung ausgewählter Bestellpositionen gegen geschützte Ampel-Entscheidungen. Siehe [Prüfung geschützter Entscheidungen](docs/PURCHASE_SIGNAL_BATCH_GUARD_19.0.5.133.0.md). Vollständige Bestellmitgliedschaft und verbindliche Bestell-/Versandübergänge bleiben offen.

Version `19.0.5.134.0` ergänzt die isolierte, exakt rechnende Summenregel je Firma, Bestellung und Produktvariante als Grundlage gegen Aufteilung gelber Artikel auf mehrere Positionen. Siehe [Summenregel](docs/PURCHASE_SIGNAL_AGGREGATE_19.0.5.134.0.md). Vollständige transaktionssichere Bestellmitgliedschaft, revisionsgebundene Gruppenentscheidungen und Aktivierung bleiben offen.

Version `19.0.5.135.0` ergänzt den isolierten kanonischen Gruppenfreigabeschlüssel einschließlich Positionsmitgliedern und Mengen-, Regel-, Bestell-, Mitgliedschafts- und Mengeneinheitenrevisionen. Siehe [Gruppenschlüssel](docs/PURCHASE_SIGNAL_GROUP_KEY_19.0.5.135.0.md). Die gesperrte Ermittlung des vollständigen Bestellstands, monotone Mitgliedschaftsrevision, geschützte Gruppenentscheidungen und operative Sperren bleiben offen.

Version `19.0.5.136.0` ergänzt den privaten Resolver sämtlicher im Transaktionssnapshot sichtbarer Bestellpositionen mit geordneten Kopf-/Positionssperren, erneuter Mitgliedschaftsprüfung und exakter rationaler Mengenumrechnung. Siehe [Bestellmitgliedschaft](docs/PURCHASE_SIGNAL_ORDER_MEMBERSHIP_19.0.5.136.0.md). Monotone Mitgliedschaftsrevision, echte Paralleltransaktionen und operative Sperren bleiben offen.

Version `19.0.5.137.0` ergänzt eine geschützte monotone Bestellmitgliedschaftsrevision für native ORM-Positionsänderungen. Siehe [Mitgliedschaftsrevision](docs/PURCHASE_SIGNAL_MEMBERSHIP_REVISION_19.0.5.137.0.md). Einbindung in den Gruppenschlüsselresolver, Paralleltransaktionsnachweis, persistente Gruppenentscheidungen und operative Sperren bleiben offen.

Version `19.0.5.138.0` verbindet die vollständige gesperrte Bestellpositionsabfrage mit dem kanonischen Gruppenschlüssel einschließlich der monotonen Mitgliedschaftsrevision. Siehe [Gruppenschlüsselresolver](docs/PURCHASE_SIGNAL_LOCKED_GROUP_KEYS_19.0.5.138.0.md). Persistente Gruppenentscheidungen, Paralleltransaktionsnachweis und operative Sperren bleiben offen.

Version `19.0.5.139.0` ergänzt die private, geschützte Persistenz von Gruppenanträgen und einmaligen Entscheidungen. Siehe [Gruppenfreigabe-Persistenz](docs/PURCHASE_SIGNAL_GROUP_STORAGE_19.0.5.139.0.md). Öffentliche Gruppenmaske, Benachrichtigung, operative Sperren und Paralleltransaktionsnachweis bleiben offen.

Version `19.0.5.140.0` ergänzt Gruppenantragsmaske, rollen- und firmengebundene Lese-/Entscheidungsrechte, unveränderliche Mengenanzeige und rollenbezogene E-Mail-Warteschlange. Siehe [Gruppenfreigabe-Oberfläche](docs/PURCHASE_SIGNAL_GROUP_UI_19.0.5.140.0.md). Operative Bestell-/Versandsperren und Paralleltransaktionsnachweis bleiben offen.

Version `19.0.5.141.0` ergänzt die private vollständige Prüfung aller aktuellen Gruppenfreigaben gegen geschützte Auditentscheidungen einschließlich Snapshot-Identität. Siehe [Gruppenfreigabeprüfung](docs/PURCHASE_SIGNAL_GROUP_GUARD_19.0.5.141.0.md). Operative Bestell-/Versandsperren und Paralleltransaktionsnachweis bleiben offen.

Version `19.0.5.142.0` bindet die vollständige Gruppenfreigabeprüfung in die nativen Bestätigungs- und Freigabeaktionen offener SAB-P-Bestellungen ein. Direkte Status-/Kennzeichenänderungen, RFQ-/Mailversand und Paralleltransaktionsnachweis bleiben offen. Siehe [Bestellaktionen](docs/PURCHASE_SIGNAL_CONFIRMATION_19.0.5.142.0.md).

Version `19.0.5.143.0` schützt direkte native Bestellstatus- und Kennzeichenänderungen durch einen privaten aktionsgebundenen Schreibbereich und prüft effektive Erstellungsdefaults. RFQ-/Mailversand, Zuordnung von Materialpositionen zu unmarkierten Bestellungen und echte Paralleltransaktionen bleiben offen. Siehe [Statusschutz](docs/PURCHASE_STATE_GUARD_19.0.5.143.0.md).

Version `19.0.5.144.0` schützt explizite native Positionszuordnungen und effektive Erstellungsdefaults gegen den Wechsel von SAB-P-Positionen in unmarkierte Bestellungen. Siehe [Positionszuordnung](docs/PURCHASE_LINE_ASSIGNMENT_GUARD_19.0.5.144.0.md). Versand, implizite ORM-Pfade, vollständige Verknüpfungsintegrität und Paralleltransaktionsnachweis bleiben offen.

Version `19.0.5.145.0` schützt bereits versendete RFQs vor Zusammenführung, prüft alle Gruppen vor Schreibzugriffen und trennt Entwürfe nach Lieferant, Firma, Währung und Lieferweg. Siehe [Merge-Vorprüfung](docs/PURCHASE_MERGE_PREFLIGHT_19.0.5.145.0.md). Tatsächlicher Mail-/Druckversand und Paralleltransaktionsnachweis bleiben offen.

Version `19.0.5.146.0` bindet die aktuelle Gruppenfreigabe in den nativen RFQ-Dialog, die RFQ-Druckaktion und die Kommentarmail-Erzeugung des Odoo-Composers ein. Offene SAB-P-Bestellungen werden nicht über den Massenmailmodus versandt. Direkte Report-/Mailpfade, bereits gerenderte Anlagen, Warteschlange und Paralleltransaktionsnachweis bleiben offen; siehe [Versandvorprüfung](docs/PURCHASE_DISPATCH_GUARD_19.0.5.146.0.md).

Version `19.0.5.147.0` ergänzt die Freigabeprüfung vor der tatsächlichen nativen PDF-/HTML-/Text-Berichtserzeugung und wählt für die beiden nativen Einkaufsberichte gezielt die Primärdatenbank. Keine vollständige SMTP-/Anlagensperre; direkte HTTP-/Odoo.sh-Integration noch offen. Siehe [Report-Versandgrenze](docs/PURCHASE_REPORT_DISPATCH_19.0.5.147.0.md).

Version `19.0.5.148.0` korrigiert die zeitliche Trennung von Composer-Anlagenberechnung und Rot-Änderung im Community-Regressionstest und ergänzt zwei verpflichtende Report-Regressionen. Die Schutzlogik bleibt unverändert. Community-Fehler der Ausgangsbasis dokumentiert; neuer Lauf offen. Siehe [Report-Regression](docs/PURCHASE_REPORT_REGRESSION_19.0.5.148.0.md).

Version `19.0.5.149.0` ergänzt einen isolierten Digest des vollständigen Bestell-Signalstands einschließlich nicht freigabepflichtiger Gruppen als Grundlage für die Warteschlangenprüfung. Vorhandene Freigabeschlüssel unverändert; keine operative Mail-/Anlagensperre. Siehe [Versand-Signalstand](docs/PURCHASE_DISPATCH_SIGNAL_DIGEST_19.0.5.149.0.md). Community-CI der Version 19.0.5.148.0 erfolgreich.

Version `19.0.5.150.0` bindet den vollständigen Versand-Signal-Digest an die vorhandene gesperrte Bestellmitgliedschaft: Gruppenfreigabeschlüssel und Digest entstehen aus demselben serverseitigen Snapshot. Bestehende Freigabewege bleiben unverändert; Beleginhalt, Queue und tatsächlicher Versand noch offen. Siehe [Gesperrter Versand-Snapshot](docs/PURCHASE_DISPATCH_LOCKED_SNAPSHOT_19.0.5.150.0.md). Beide GitHub-Prüfungen der Version 19.0.5.149.0 erfolgreich.

Version `19.0.5.151.0` ergänzt den isolierten, versionierten Fingerabdruck kaufmännischer Bestellwerte einschließlich Textpositionen, Preise, Rabatte, Liefer-/Zahlungsbedingungen und Steuerzuordnung. Noch kein ORM-Adapter, keine Freigabe und keine operative Versandsperre. Siehe [Beleg-Fingerabdruck](docs/PURCHASE_DISPATCH_DOCUMENT_19.0.5.151.0.md). Beide GitHub-Prüfungen der Version 19.0.5.150.0 erfolgreich.

## 5. Noch technisch/fachlich abzuarbeiten

- aktuellen Odoo.sh-Upgrade- und Integrationstestlauf für den jeweils aktuellen Entwicklungsstand (derzeit `19.0.5.176.0`) nachweislich grün abschließen und Buildlogs prüfen,
- expliziter Upgrade-Test auf bestehender/produktionsnaher Datenbank,
- Browser-/Mobil-Smoke-Test,
- reales Projekt Ende-zu-Ende,
- Alt-Excel gegen Odoo vergleichen,
- ABB-DATANORM praktisch prüfen,
- Lageranfangsbestände und Anfangsbewertung,
- Pflichtdokumente/Rollen/Managementgrenzen,
- **gelben und roten Artikel-Ampel-Freigabeworkflow vollständig implementieren und testen**,
- Geschäftsführer- und Einkaufsleiter-Benutzer/E-Mail für Ampelfreigaben konfigurierbar machen,
- Handbuch und Produktivcheckliste finalisieren,
- Backup-/Rollback-Test,
- erst nach vollständiger Abnahme Merge in `main`.

---

## 6. Entwicklungsregeln

- `main` bleibt stabil und wird vor der Abnahme nicht als Entwicklungsbranch benutzt.
- Entwicklungsbranch: `agent/leitfaden-gesamtstand`.
- Keine Architekturideen außerhalb dieses Leitfadens ohne fachliche Freigabe.
- Reale Odoo.sh Buildfehler haben Vorrang vor neuen Komfortfunktionen.
- Historische Angebots-, Stücklisten-, Dokument-, Zeit- und Lagerwerte dürfen durch spätere Stammdatenänderungen nicht rückwirkend verfälscht werden.
- Mitarbeiter-App, Kundenportal und vollständige Dokumentation sind fester V1-Umfang.
- Interne Informationen dürfen niemals automatisch ungefiltert an Kunden veröffentlicht werden.
- Kundenfreigaben müssen bewusst und serverseitig berechtigt erfolgen.
- Ohne grüne technische Abnahme und vollständige Dokumentation erfolgt kein Merge in `main`.

Version `19.0.5.152.0` ergänzt den privaten Odoo-Feldadapter und den kombinierten gesperrten Signal-/Belegsnapshot einschließlich Anzeigezeilen. Noch keine operative Versandfreigabe. Siehe [Versand-Belegadapter](docs/PURCHASE_DISPATCH_ADAPTER_19.0.5.152.0.md).

Version `19.0.5.153.0` ergänzt isolierte, getrennte Fingerabdrücke für Mailpayload (Empfänger, Inhalte, tatsächliche Anlagenbytes) und finalen SMTP-Umschlag/MIME. Keine operative Queue-/SMTP-Sperre; siehe [Versand-Umschlag](docs/PURCHASE_DISPATCH_ENVELOPE_19.0.5.153.0.md). Beide GitHub-Prüfungen der Version 19.0.5.152.0 erfolgreich.

Version `19.0.5.154.0` ergänzt einen privaten, noch nicht aktiv aufgerufenen Odoo-Mailadapter und einen Fingerabdruck der vollständigen vorbereiteten Varianten vor MIME-Aufbau. Kein Queue-/SMTP-Eingriff. Beide GitHub-Prüfungen der Version 19.0.5.153.0 erfolgreich. Siehe [Native Mailvarianten](docs/PURCHASE_DISPATCH_PREPARED_19.0.5.154.0.md).

Version `19.0.5.155.0` ergänzt eine geschützte, einmalige persistente Versandaufnahme pro Mail mit Benutzer-, Firmen-, Bestell- und Nachrichtenidentität sowie drei Digests. Keine aktive Versandfreigabe und keine Änderung bestehender Mails oder Bestellungen; Herkunft, Aktualität der PDF und SMTP-Prüfung bleiben offen. Beide GitHub-Prüfungen der Version 19.0.5.154.0 erfolgreich. Siehe [Versandaufnahme-Persistenz](docs/PURCHASE_DISPATCH_BINDING_19.0.5.155.0.md).

Version `19.0.5.156.0` ergänzt fünf registrierte Odoo-ORM-/ACL-Regressionen für die private Versandaufnahme. Keine operative Versandänderung. Beide GitHub-Prüfungen der Version 19.0.5.155.0 erfolgreich (173 Community-Tests); bewusst fehlende ACL im Registry-Log sichtbar. Siehe [ORM-/ACL-Regressionen](docs/PURCHASE_DISPATCH_BINDING_ORM_19.0.5.156.0.md).

Version `19.0.5.158.0` ergänzt die isolierte gemeinsame Mindestbestandsplanung je Firma, Lager, Produktvariante und Referenzeinheit mit einer einzigen ausdrücklich ausgewählten Auffüllzuordnung. Noch keine operative Änderung; Bestands-/Zugangsadapter, echte Transaktionssperren und Odoo-Integration bleiben offen. Siehe [Mindestbestandsplanung](docs/MINIMUM_STOCK_PLAN_19.0.5.158.0.md).

Version `19.0.5.159.0` ergänzt einen rein lesenden, noch nicht operativ verbundenen Adapter für offene bestätigte native Wareneingangsbewegungen bei einstufigen Lagerwegen. Keine Bestellmengenänderung; vollständige Bestands-/Bedarfserfassung, Mehrstufenwege, offene RFQs, Legacy-Deduplizierung und Sperren bleiben offen. Siehe [Native Zugänge](docs/MINIMUM_STOCK_NATIVE_RECEIPTS_19.0.5.159.0.md). Beide GitHub-Workflows der Version 19.0.5.158.0 erfolgreich.

Version `19.0.5.160.0` ergänzt einen rein lesenden Adapter für native offene Bestellentwürfe getrennt von physischen Zugängen, einschließlich eindeutiger Bedarfsbindung, direktem Lagerweg und Einheitenumrechnung. Keine operative Bestelländerung; explizite Lagerzuordnung unbestellter Bedarfe, vollständige Bestandsaufnahme, Deduplizierung und gemeinsame Sperren bleiben offen. Beide GitHub-Workflows der Version 19.0.5.159.0 erfolgreich. Siehe [Native Bestellentwürfe](docs/MINIMUM_STOCK_NATIVE_RFQS_19.0.5.160.0.md).

Version `19.0.5.162.0` ergänzt die rein lesende Prüfung eines ausdrücklich ausgewählten Lagers für einen noch ungebundenen Materialbedarf, einschließlich Firmen-, Lieferweg-, Einheiten- und Historienprüfung. Keine automatische Lagerzuordnung und keine operative Änderung. Persistenz, historischer Reservierungsabgleich, gemeinsame Sperren und Odoo.sh-Abnahme bleiben offen. Die Lieferanten-UI aus Version 19.0.5.161.0 bleibt unverändert. Siehe [Lager-Geltungsbereich](docs/MINIMUM_STOCK_REQUIREMENT_SCOPE_19.0.5.162.0.md).

Version `19.0.5.163.0` ergänzt die rein lesende Diagnose historischer Reservierungen je Produkt, Bedarf und historischer Einheit. Keine automatische Lagerzuordnung, keine operative Änderung. Vollständigkeit, native Quant-Verrechnung und gemeinsame Sperren bleiben offen. Beide GitHub-Workflows der Version 19.0.5.162.0 erfolgreich. Siehe [Reservierungsprüfung](docs/MINIMUM_STOCK_RESERVATION_AUDIT_19.0.5.163.0.md).

Version `19.0.5.164.0` verbindet native Zugangs- und RFQ-Evidenz in einer isolierten bestätigten/bedingten Deckungsdiagnose. Keine operative Bestelländerung; persistente Lagerzuordnung, vollständige Reservierungs-/Quant-Sicht und gemeinsame Sperren bleiben offen. Beide GitHub-Workflows der Version 19.0.5.163.0 erfolgreich. Siehe [Native Beschaffungsdeckung](docs/MINIMUM_STOCK_COVERAGE_19.0.5.164.0.md).

Version `19.0.5.165.0` ergänzt die rein lesende native Quant-Evidenz je Firma, Lager, Produkt und Referenzeinheit. Negative Mengen bleiben sichtbar; native und SAB-P-Reservierungen werden nicht ungeprüft verrechnet. Beide GitHub-Workflows der Version 164.0 erfolgreich. Keine operative Aktivierung; siehe [Native Quant-Evidenz](docs/MINIMUM_STOCK_NATIVE_QUANTS_19.0.5.165.0.md).

Version `19.0.5.166.0` ergänzt den lesenden Abgleich nativer Quant- und Bewegungszeilenreservierungen je Lagerort, Los und Paket, mit bedarfsbezogener Diagnose nur bei exakter Übereinstimmung. Beide GitHub-Workflows der Version 165.0 erfolgreich. Keine operative Aktivierung; siehe [Reservierungszuordnung](docs/MINIMUM_STOCK_RESERVATION_MATCH_19.0.5.166.0.md).

Version `19.0.5.167.0` härtet die isolierte Reservierungszuordnung gegen Scheinzuordnungen mit Nullmenge und unterstützt exakte rationale Mengen. Eine echte Odoo-Regression für Wareneingang, konkurrierende Materialbewegungen, Teilreservierung und Entreservierung ist im bereits ausgewählten Community-Testfall ergänzt; Ausführung im neuen CI-Lauf noch offen. Beide GitHub-Workflows der Version 166.0 erfolgreich. Keine operative Aktivierung; siehe [Reservierungszyklus](docs/MINIMUM_STOCK_RESERVATION_CYCLE_19.0.5.167.0.md).

Version `19.0.5.167.1` korrigiert die Odoo-19-Testfixture des nativen Reservierungszyklus: `stock.move` akzeptiert das alte Feld `name` nicht. Der Community-Lauf für 167.0 meldete 0 Failures und 1 Error bei 228 Tests. Keine Änderung der operativen Lagerlogik oder der fünf Sollprüfungen. Neuer Community-/Odoo.sh-Nachweis offen. Siehe [Testfixture-Korrektur](docs/MINIMUM_STOCK_RESERVATION_CYCLE_FIX_19.0.5.167.1.md).

Version `19.0.5.168.0` speichert einen privaten unveränderlichen Lagerplanungsnachweis pro Bedarf, ohne operative Zuteilung. Beide GitHub-Workflows von 167.1 erfolgreich; Revisionen, erneute gesperrte Validierung, vollständiger Historienabgleich und Odoo.sh-Abnahme offen. Siehe [Lagerplanungsnachweis](docs/MINIMUM_STOCK_SCOPE_BINDING_19.0.5.168.0.md).

Version `19.0.5.169.0` ergänzt private unveränderliche Änderungsnachweise zur Lagerplanung mit erwarteter Revision, Pflichtbegründung und Datenbank-Eindeutigkeit; ursprüngliche Zuordnung bleibt erhalten. Beide GitHub-Workflows von 168.0 erfolgreich. Keine operative Aktivierung; gemeinsame Geschäftsdaten-/Bestellsperren und Odoo.sh-Nachweis offen. Siehe [Lagerplanungsrevision](docs/MINIMUM_STOCK_SCOPE_REVISION_19.0.5.169.0.md).

Version `19.0.5.170.0` ergänzt die rein lesende erneute Prüfung der letzten gespeicherten Lagerplanungsrevision gegen die aktuellen Geschäftsdaten und erwartete Revision. Beide GitHub-Workflows von 169.0 erfolgreich. Keine operative Aktivierung; gemeinsame Transaktionssperren, Historienabgleich und Odoo.sh-Nachweis offen. Siehe [Aktualitätsprüfung](docs/MINIMUM_STOCK_SCOPE_CURRENT_19.0.5.170.0.md).

Version `19.0.5.171.0` ergänzt eine private, lagerübergreifende Transaktionssperre je Firma und Produkt mit tatsächlicher Zeilenversionierung. Keine operative Aktivierung; gemeinsame Schreibpfade, echte Paralleltransaktionen und Retry-Grenze bleiben offen. Beide GitHub-Prüfungen von 170.0 erfolgreich. Siehe [Transaktionssperre](docs/MINIMUM_STOCK_TRANSACTION_GATE_19.0.5.171.0.md).

Das CI-Abnahmepaket vom 10.12.2026 ergänzt fünf echte PostgreSQL-Paralleltransaktionstests der privaten Sperrtabelle auf einer frischen Community-Testdatenbank. Beide GitHub-Prüfungen des Ausgangsstands 171.0 erfolgreich. Keine Änderung der Modulversion oder der operativen Geschäftslogik. Neuer PostgreSQL-/Community-Lauf und Odoo.sh-Nachweis offen. Siehe [Parallelprüfung](docs/MINIMUM_STOCK_TRANSACTION_GATE_POSTGRES_CI_2026-12-10.md).

Version `19.0.5.172.0` verbindet die aktuelle explizite Lagerzuordnung, native Quant-/Reservierungsevidenz und historische Reserve-/Release-Prüfung zu einer gemeinsamen physischen Fehlmengendiagnose ohne doppelte Anrechnung freien Bestands. Die beiden GitHub-Workflows des Ausgangs-SHA 0c83639b sind erfolgreich (230 Community- und 5 PostgreSQL-Tests). Keine operative Aktivierung; vollständige Bedarfserfassung, historische Zuordnung, Sperrteilnahme und Odoo.sh offen. Siehe [Physische Fehlmengendiagnose](docs/MINIMUM_STOCK_PHYSICAL_DEFICIT_19.0.5.172.0.md).

Version `19.0.5.173.0` ergänzt die private serverseitige Ermittlung des aktiven Pflichtbedarfs je Firma/Produkt mit Vergleich der sichtbaren Zeilenzahl und einer erhöht gelesenen Gesamtzahl, sowie Prüfung aller aktuellen Lagerzuordnungen vor der gemeinsamen physischen Fehlmengendiagnose. Keine operative Aktivierung; bestellte oder historisch gebundene Bedarfe blockieren die Diagnose weiterhin. Beide GitHub-Workflows von 172.0 erfolgreich. Siehe [Bedarfsumfang](docs/MINIMUM_STOCK_DEMAND_SET_19.0.5.173.0.md).

Version `19.0.5.174.0` verbindet die gemeinsame physische Fehlmengendiagnose mit bestätigten nativen Zugängen und bedingten RFQs in einer privaten Lesekette. Projektgebundene Mehrmengen werden nicht als freier Bestand gewertet. Beide GitHub-Workflows von 173.0 erfolgreich. Keine operative Aktivierung; gebundene/historische Bedarfe, vollständige Evidenz und Sperrteilnahme bleiben offen. Siehe [Gemeinsame Deckungsdiagnose](docs/MINIMUM_STOCK_POOLED_COVERAGE_19.0.5.174.0.md).

Version `19.0.5.175.0` ergänzt den isolierten historischen Abgleich bestätigter Bestellpositionen mit Teilzugängen, Rückgaben, Rückständen und tatsächlichen offenen Bewegungen; kein doppelter Ansatz abgeschlossener Zugänge. Beide GitHub-Workflows von 174.0 erfolgreich. Noch kein ORM-Adapter oder operativer Aufruf; siehe [Bestellhistorie](docs/MINIMUM_STOCK_BOUND_RECEIPT_HISTORY_19.0.5.175.0.md).

Version `19.0.5.177.4` schützt die einmal angelegte Bedarfsidentität einer nativen Bestellposition vor direktem Entfernen, Ersetzen oder nachträglichem Anheften. Unveränderte Identität und bisher erlaubte Bestellkopfwechsel bleiben möglich. Keine Historienkorrektur, keine Mindestbestandsänderung. [Paketnachweis](docs/NATIVE_PURCHASE_REQUIREMENT_IMMUTABILITY_19.0.5.177.4.md).

Version `19.0.5.178.0`: zentrales Backend-Formularlayout ohne Chatter, volle Breite; isolierter Chromium-Test auf Desktop und schmaler Ansicht erfolgreich. Live-Odoo-Abnahme offen. Die fünf Benutzerkorrekturen (Layout, Bestellaggregation, Rechnungstrennung, Wareneingang und Kundenlieferschein) sind verbindlich priorisiert: [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version 19.0.5.178.1: automatische native Restlieferung für SAB-P-Eingänge ohne Stornierung offener Mengen durch den Backorder-Dialog oder Vorgangsart Never; keine Änderung gemeinsamer Einstellungen. Bestehende native Tests erweitert, lokale isolierte Methodenkörperprüfungen erfolgreich, Live-Odoo-Abnahme offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.3`: Nullmengen-Sperre je SAB-P-Lieferanteneingang vor nativer Validierung und endgültiger Buchung, isolierte Methodenkörperprüfungen, native Regressionen und verbindliche Ergänzungen zu Matrix/NTG. Keine historische Reparatur; Community-/Odoo.sh-Abnahme des Kandidaten offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.4`: gezielte Wiederherstellung fehlender direkter Restwareneingänge mit Mengenlückenkennzeichnung, Rollenprüfung, Bestell-/Positionssperren und nativer Erzeugung ohne Buchung; kein automatischer Upgrade-Massenrepair. Elf isolierte Prüfungen bestanden; native CI/GUI offen. Siehe [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.5`: Schutz vor destruktiver Sammelentfernung nativer Wareneingangspositionen sowie echte Regression für drei Bestellzeilen mit gemischter Null-/Teil-/Restlieferung. Neun isolierte Prüfungen bestanden; native CI/GUI noch offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.6`: Korrektur der drei im nativen CI von 178.5 beobachteten Fehler (nicht vorhandenes Legacy-Bewegungsfeld, synthetische Produktanlage/Bestellzeilentext). Zehn isolierte Guard-Prüfungen bestanden; native CI und Odoo.sh des neuen Kandidaten offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.7`: bestellpositionsbezogene, schreibgeschützte Wareneingangsübersicht mit offenen Mengen, Status und Filter. Aggregation, direkte Buchung in Übersicht und GUI offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.8`: direkte Navigation aus der Wareneingangsübersicht zu noch offenen nativen Lieferanteneingängen je Bestellposition; explizite Wiederherstellung ohne Buchung auch aus der Übersicht. Keine direkte Mengeneingabe in der Übersicht, keine automatische Reparatur. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.9`: interne Projekt-/Verteilerzuordnung aus dem neu erzeugten nativen Bestellzeilentext entfernt, explizite Lieferantenartikelnummer und relationale Zuordnung bleiben erhalten. Keine Umgruppierung oder historische Änderung. Native CI und Lieferanten-PDF/GUI offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.10`: fehlende einzelne Bestellbewegungen auch bei einem anderen noch offenen, unbenutzten direkten Eingang erkennen und explizit wiederherstellen. Zeilenbezogene Aktionen; Bestell-, Picking-, Bewegungs- und Detailzeilensperren, Mengen-/Historiennachprüfung. Native CI und GUI offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.11`: bestehende SAB-P-Wareneingangsrollenprüfung auch am finalen Buchungspunkt, isolierte und native Regressionen. Keine Historienänderung. Beide GitHub-Workflows von 178.10 erfolgreich, gesonderte Mindestbestandsdiagnose weiterhin rot. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.12`: native Zusammenführung von Bestellentwürfen nach identischen Geschäftskonditionen; abweichende Zahlungsbedingungen, Steuerposition, Incoterm, Lieferantenreferenz, SAB-P-Lieferant und Konditionstext bleiben getrennt. Bestehende Sperren und Bestellzeilen erhalten. Echte Artikelaggregation und Mehrfachallokation noch offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).


Version `19.0.5.178.13`: Lieferantenreport ohne interne Projekt-/Verteiler-/Materialanforderungsfelder, native HTML-Renderregressionen und gesonderte strikte 7→3-Diagnose der tatsächlichen Bestellerzeugung. Keine operative Aggregation. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.14`: QWeb-Laufzeitfehler der Lieferantenreport-Einheitenanzeige aus 178.13-Community-CI korrigiert, native Renderregression erweitert; tatsächliche Aggregation und neue CI/GUI-Abnahme offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.15`: direkte Liefermengenerfassung im Bestellungsdialog; native Validierung und Restmengen-/Rechnungsprüfung, lokale Mengenregressionen; native CI und GUI offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.16`: synthetischen Dreiartikel-Testaufbau der operativen Liefermengenerfassung nach tatsächlichem Community-Fehler korrigiert; keine fachlichen Assertions entfernt. Native Abnahme erneut erforderlich. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.17`: ausdrückliche Bestätigung pro überlieferter offener Position im direkten Erfassungsdialog, Übermenge sichtbar, Bestellmengen geschützt, native Historiennotiz, isolierte und native Regressionen; neue native/GUI-Abnahme offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).


Version `19.0.5.178.18`: direkte Liefermengenerfassung verwirft alte Überlieferungsbestätigung auch bei ORM/RPC-Mengen-/Zuordnungsschreibvorgängen, native Regression erweitert; neue CI/GUI offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.19`: explizite Restwareneingangswiederherstellung nach einer abgeschlossenen direkten, bestellmengenwirksamen Lieferantenretoure. Vorhandener nativer Historienabgleich wird operativ wiederverwendet; keine automatische Gegenbuchung, keine historische Mengenänderung. Native Abnahme offen. [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

Version `19.0.5.178.20`: isolierte bestehende Recovery-Scope-Tests nach tatsächlichem roten CI-Lauf an den neuen geprüften Retourenpfad anbinden; keine Änderung produktiver Methoden. 24 lokale isolierte Tests bestanden. Neue CI offen.


Version `19.0.5.178.21`: Listenlayout für Beschaffungs-Dashboard und Projektübersicht, bestehende Aktionen und Rollen erhalten, isolierte Chromium-Prüfung bestanden; native CI/GUI offen. [Paketnachweis](docs/OVERVIEW_LIST_LAYOUT_19.0.5.178.21.md). Benutzerpunkte 9–13 in [Benutzerabnahme](docs/BENUTZERABNAHME_2026-12-10.md).

## 19.0.5.178.23 – direkte Bestellfreigabe (Punkt 10)
Der operative Formularweg ist jetzt direkt aus Entwurf, gesendeter Anfrage oder alter ausstehender Freigabe vorgesehen. Die redundanten Vorlage-/Auslöseaktionen (einschließlich irreführender Listenaktion „Bestellungen erzeugen“) wurden entfernt. Der serverseitige Freigabepfad führt Bestätigungs-, Analytik- und Artikelgruppenprüfung aus, sichert den Bestellkopf und behandelt abgeschlossene/stornierte SAB-P-Belege nicht erneut. Normale Einkäufer behalten Vorbereitung, Anfragen, Lieferantenzusammenführung und Versand, jedoch keine Freigabeberechtigung. Alte programmatische Vorlagen bleiben aus Kompatibilitätsgründen erreichbar; keine vorgelagerte Vorlage mehr als Voraussetzung der Bedienung. [Paketnachweis](docs/DIRECT_PURCHASE_APPROVAL_19.0.5.178.23.md). Native CI und Odoo.sh-/GUI-Abnahme offen.

## 19.0.5.178.24 – Freigabe-Leerprüfung und reversible Nullsetzung im Wareneingang
Tatsächlicher roter Community-Lauf 48767583834 (1 Fehler von 287 Tests: leere Direktfreigabe nicht gesperrt). Operative positive Artikelprüfung an beiden Übergängen, gesamte Vorprüfung vor Nebenwirkungen. Einzelnes Zurückstellen/Wiederherstellen im Liefermengendialog ohne Lageränderung; zurückgestellte Zeilen ausgegraut, serverseitig gegen positive Menge gesichert. Native Verfügbarkeitsaktion nur bei SAB-P-Eingängen ausblenden; native Retourenregel bereits auf done begrenzt. Sieben plus fünf isolierte lokale Prüfungen erfolgreich. Neue CI/Odoo.sh/GUI noch offen. [Nachweis](docs/PURCHASE_APPROVAL_AND_RECEIPT_SKIP_19.0.5.178.24.md).


## 19.0.5.178.25 – Projektzuordnung bei Ersatzlieferung
Punkte 4/11/13: Neue Projektzuordnungslisten berücksichtigen gebuchte, eindeutig verknüpfte Lieferantenretouren mit protokollierter Reservierungsfreigabe; keine historische Änderung. Alter Methodenkörper 5 Fehler von 12 isolierten Fällen, neuer 12/12 erfolgreich. Native Regression für Rückgabe und zwei Ersatz-Teilbuchungen ergänzt; CI/GUI offen. Ausgangs-SHA Community 289 Tests erfolgreich, bekannte Sollproben Aggregation 7 statt 3 und Mindestbestand 20 statt 15 weiterhin rot. [Nachweis](docs/RECEIPT_RETURN_PROJECT_ASSIGNMENT_19.0.5.178.25.md).


Version `19.0.5.178.26`: dynamische Materialmatrix mit direktem Einstieg aus Auftrag/Projekt und bestehenden technischen/einkaufsseitigen Bearbeitungs- und Freigabeaktionen. [Nachweis und Grenzen](docs/MATERIAL_MATRIX_19.0.5.178.26.md). Native Bestellaggregation, direkte Matrixzellenbearbeitung und Abnahme offen.

## 19.0.5.178.27 – Material-EK je Verteiler und gesamt
[Nachweis und offene Abnahme](docs/MATERIAL_MATRIX_COSTS_19.0.5.178.27.md). Operative Kostenübersicht in Auftrags-/Paketmatrix, verbindliche und optionale Kosten getrennt, individuelle bekannte Technikreferenzen und unbekannte Preise korrekt ausgewiesen. Native CI und GUI des Kandidaten, direkte Matrixbearbeitung, Bestellaggregation, NTG und Mindestbestand offen. Keine historische oder produktive Datenänderung.

## 19.0.5.178.28 – Beschaffungsspalten in der Materialmatrix
[Nachweis und offene Abnahme](docs/MATERIAL_MATRIX_PROCUREMENT_19.0.5.178.28.md). Artikelnummer, Lieferant, Liefertermine mit Bestellreferenz, Fehlmenge und Bestellnummern in der vorhandenen Auftrags-/Paketmatrix aus echten Zuordnungen; keine Buchungs-/Mengenänderung oder Rechteerweiterung. 14 isolierte Prüfungen bestanden; native CI/GUI, direkte Zellenbearbeitung, Aggregation und NTG offen.


## 19.0.5.178.29 – Matrix-Scroll und Lieferantenauswahl-Regression
[Nachweis und offene Abnahme](docs/MATRIX_SCROLL_AND_SUPPLIER_REGRESSION_19.0.5.178.29.md). Ausgangs-Community-CI 48820143730: 1 Fehler von 294 Tests (0 native Bestellungen statt 2 nach nicht abgeschlossenem Lieferantenauswahldialog). Test führt den vorhandenen Dialog vollständig aus, behält sämtliche Beschaffungsassertionen. Matrix markiert scrollbaren Bereich und hält Pos./Artikel auf Desktop sichtbar. Keine Bestellmengen-/Lageränderung. Native CI und GUI des Kandidaten offen.


## 19.0.5.178.30 – Excel-Export der Materialmatrix
[Nachweis und offene Abnahme](docs/MATERIAL_MATRIX_EXPORT_19.0.5.178.30.md). Downloadaktion in Auftrags-/Projektmatrix und aktiver Einkaufs-Gesamtstückliste; echte XLSX mit dynamischen Spalten, Kosten-/Beschaffungsreferenzen, numerischen Mengen/gerundeten EK und Textschutz. Keine neue Mengenberechnung oder Buchung, keine Rechteerweiterung. Vier isolierte XLSX-Prüfungen bestanden; native CI, HTTP-/Rollen-/GUI-Abnahme und praktische Druckausgabe offen. Aggregation, direkte Zellenbearbeitung und NTG bleiben offen.

## 19.0.5.178.31 – direkte Bearbeitungseinstiege aus der Materialmatrix
[Nachweis und offene Abnahme](docs/MATERIAL_MATRIX_DIRECT_EDIT_19.0.5.178.31.md). Technische Mengen verlinken auf die jeweiligen Originalpositionen, Ergänzung mit expliziter Verteilerauswahl, Einkauf-Artikel/Lieferant auf vorhandene Dialoge. Keine neue Mengen-/Buchungslogik, Inline-Editierung und GUI/CI offen. Ausgangs-CI erfolgreich, separate Aggregations- und Mindestbestandsproben weiter rot.

## Paket 19.0.5.178.32 – direkter Ergänzungsdialog in der Matrix

[Nachweis und offene Abnahme](docs/MATERIAL_MATRIX_ZERO_CELL_19.0.5.178.32.md). Roter nativer Ausgangstest 48853499736: Reihenfolge der identischen Verteiler-IDs; stabile Auswahlreihenfolge hergestellt. Nullzelle eines aktuellen Artikels öffnet einen ausdrücklich zu speichernden technischen Ergänzungsdialog mit exakter Verteiler- und Produktidentität; keine fremden Preis-/LV-/Ursprungswerte übernommen. Lokale isolierte Aktions-/Renderer-/Node-Prüfungen erfolgreich. Native neue CI und GUI offen; keine Aussage über Bestellaggregation, Mindestbestand, NTG oder Revisionsabrechnung als gelöst.

Version `19.0.5.178.34` bindet den vorhandenen NTG-Faktor für neue Kalkulationspositionen in Vorschau und operative Preisberechnung ein; historische Preisbindungen bleiben unverändert. Kontrollierte Umklassifizierung gebundener Entwürfe und GUI/CI-Abnahme noch offen. Siehe [NTG-Rechenweg](docs/NTG_PRICE_FACTOR_19.0.5.178.34.md).


### 12.12.2026 – 19.0.5.178.35: Operative native Mindestbestandsauffüllung (Teilumfang)

Gemeinsamer Auffüllrest beim nativen Bestellvorschlag im belegten direkten Ein-Lager-Fall ohne Lagerhistorie. Offene RFQs und vollständig offene direkte Zugänge berücksichtigt, manuelle Mengen unverändert. Bestehende Historie und mehrdeutige Lagerwege für automatische Auffüllung gesperrt. 10 isolierte Tests erfolgreich; native CI, Teilwareneingang/Retouren, volle Transaktionsabdeckung, GUI und Gesamtfreigabe offen. Details: [docs/MINIMUM_STOCK_NATIVE_ORDERING_19.0.5.178.35.md](docs/MINIMUM_STOCK_NATIVE_ORDERING_19.0.5.178.35.md).


### 12.12.2026 – 19.0.5.178.36: Mindestbestand bei vollständig retournierter nativer Fremdbestellung

Ausgang 178.35: Community 304 Tests, PostgreSQL 5 Tests, beide separat ausgeführten Mindestbestandsproben PASS (15 statt 20); Aggregationsprobe weiterhin 7 statt 3. Ab 178.36 müssen die beiden zuvor erfolgreichen Mindestbestandsproben zwingend bestehen. Im unverändert leeren und geprüften direkten Lagerumfang wird ein vollständig retournierter, nicht SAB-P-bedarfgebundener nativer Einkauf nur bei tatsächlich offenen, vollständig abgeglichenen Ersatzbewegungen angerechnet. Kein positiver Nettobestand, keine SAB-P-Historie, keine Änderung alter Buchungen. 7 isolierte Kandidatenprüfungen erfolgreich; neue native Regression und CI-/Odoo.sh-/GUI-Abnahme offen. [Nachweis](docs/MINIMUM_STOCK_FULL_RETURN_19.0.5.178.36.md).


### 12.12.2026 – 19.0.5.178.37: Vollständig projektreservierte native Teilzugänge

Ausgang 178.36: Community 305 reguläre Tests, PostgreSQL 5 Tests, beide verpflichtenden Mindestbestandsproben PASS, native Aggregationsprobe weiterhin 7 statt 3. Teilpaket: automatische gemeinsame Auffüllung berücksichtigt direkt gebuchte projektgebundene Teilzugänge nur bei exakt abgeglichenen nativen Bewegungen, SAB-P-Zugangsjournal, individuellen Reservierungen und vollständig projektreserviertem physischem Bestand. Normale Picking-Abschlüsse für konfigurierte Mindestbestandsartikel verwenden den bestehenden Firma/Produkt-Transaktionszaun. Keine Änderung historischer Bewegungen. Freier physischer Bestand, gebundene Retouren, Kommissionierung und nicht kooperierende Schreibpfade weiterhin offen. 5 isolierte lokale Abgleichprüfungen erfolgreich; neue native CI, GUI und Odoo.sh offen. [Nachweis](docs/MINIMUM_STOCK_RESERVED_PARTIAL_RECEIPT_19.0.5.178.37.md).


### 12.12.2026 – 19.0.5.178.38: Abgeglichene Vollzugänge und freier Überschuss

Ausgang 178.37: Community 306 native Tests, PostgreSQL 5 Tests, beide verpflichtenden Mindestbestandsproben PASS; native Aggregationsprobe weiterhin 7 statt 3. Gemeinsame operative Auffüllung berücksichtigt im direkt abgeglichenen Ein-Lager-Fall nun vollständige projektgebundene Zugänge und den tatsächlich freien physischen Überschuss nach allen belegten Projektreservierungen. Offene Restbewegungen werden getrennt und nicht doppelt gezählt. Nullmengen nach gemeinsamer Neuberechnung erzeugen keine Bestellung. Keine automatische neue Projektreservierung, keine historische Buchungsänderung. Bei ungedeckten nicht disponierten Bedarfen und freiem Bestand, gebundenen Retouren, Kommissionierung oder nicht abgeglichener Historie weiterhin sichere Sperre. Neun isolierte lokale Funktionsausschnitt-Prüfungen erfolgreich; vier neue native Regressionen ergänzt, neue CI/GUI/Odoo.sh noch offen. [Nachweis](docs/MINIMUM_STOCK_VERIFIED_FREE_RECEIPTS_19.0.5.178.38.md).

### 12.12.2026 – 19.0.5.178.39: Exakte Lieferantenartikel im nativen Bestellvorschlag

Ausgang 178.38: 310 native Tests ohne Fehler, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS; 7→3-Aggregationsprobe weiterhin rot. Die tatsächliche Bestellerzeugung prüft gewählte Lieferantenartikel vor Nebenwirkungen auf aktive, aktuell gültige, produktgenaue Identität und vorhandene Artikelnummer. Lieferantenbeschreibung ohne geerbten Fremdlieferantenkontext, exakte Nummer der gewählten Zuordnung. Acht isolierte lokale Prüfungen erfolgreich, zwei neue native Regressionen und bestehender Auswahltest erweitert. Neue CI, Odoo.sh und GUI offen; keine historische Änderung, keine operative Aggregation. [Nachweis](docs/NATIVE_SUPPLIER_ARTICLE_19.0.5.178.39.md).

Version `19.0.5.178.40`: roter Schnelltest 48927736161 (drei AttributeErrors der bisherigen isolierten Beschreibungsharness) korrigiert. Tatsächlicher Helper im Test gebunden, drei bisherige Erwartungswerte unverändert, Vorprüfung weiter verbindlich. 11 lokale Ausschnitt-/Harness-Tests bestanden. Neue CI offen; keine Abnahme. [Nachweis](docs/NATIVE_SUPPLIER_ARTICLE_19.0.5.178.39.md).


### 12.12.2026 – 19.0.5.178.41: Projektübersicht in Bedarfseinheiten

Operative Umrechnung nativer Bestell-/Empfangsmengen in der vorhandenen Projektübersicht, bei Pack-/Rolleneinheit direkte Auswertung der nach Odoo-Empfangslogik zählenden Bewegungen statt gerundeter Packanzeige. Projekt-EK-Fortschritt korrigiert, keine Lager- oder Historienänderung. 15 isolierte lokale Funktionsprüfungen bestanden; zwei native Regressionen ergänzt; neue CI, Odoo.sh, Rollen-/GUI-Abnahme und Aggregation offen. [Nachweis](docs/PROJECT_PROCUREMENT_UOM_19.0.5.178.41.md).

### 12.12.2026 – 19.0.5.178.42: Materialidentität und Bedarfseinheiten

Native Bestellpositionen mit Materialzuordnung prüfen Artikel und kompatible Einheit bei Anlage/Änderung und im Freigabe-Preflight. Die Materialbedarfsliste und das Formular zeigen Bestell-/Nettoempfangsmengen in Bedarfseinheiten mit expliziter Fehleranzeige bei inkonsistenter Historie; native Rechnungsmenge bleibt in klar beschrifteter Bestelleinheit. 11 isolierte Prüfungen bestanden; native Regressionen ergänzt; neue CI, Odoo.sh und GUI offen. Ausgang 178.41: 314 native Tests und zwei Mindestbestandsproben erfolgreich, Aggregation weiterhin 7 statt 3. Keine historische Änderung, keine operative Aggregation. [Nachweis](docs/NATIVE_MATERIAL_VALIDATION_19.0.5.178.42.md).


### 12.12.2026 – 19.0.5.178.43: Direkte Freigabe markierter Bestellungen

Der verbliebene native RPC-Einstieg action_sab_direct_order hat bisher zuerst Bestellköpfe zusammengeführt und dann den überholten Vorlageschritt ausgeführt. Er nutzt jetzt den bestehenden direkten Freigabeweg für die gesamte Auswahl ohne Zusammenführung, mit Kopf-/Mitgliedschaftssperre, Rechte-/Ampelprüfung, vollständiger Vorprüfung und idempotenter Buchung. Die Listenaktion ist für Bestellfreigeber und Administratoren sichtbar. Keine automatische E-Mail. Zwei native Regressionen ergänzt; CI/GUI/Odoo.sh des Kandidaten noch nicht nachgewiesen. Keine Aggregation oder historische Datenänderung. [Nachweis](docs/DIRECT_BULK_APPROVAL_19.0.5.178.43.md).


### 12.12.2026 – 19.0.5.178.44: Projektübersicht bei ausgeblendeter Statusspalte

Ausgang 178.43: 317 reguläre native Odoo-Tests, 5 PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich; separate Aggregation weiterhin 7 statt 3. Tatsächlicher Chromium-Fehler bei ausgeblendeter optionaler Statusspalte reproduziert (1600/900 px); Layoutselektoren an obligatorische Projektidentitäten gebunden. Beschaffungs-Dashboard: Projekt-Nr./Name vor MA-Nr., redundanter Paketname optional. 2 lokale Browser-Testmethoden mit Kandidat erfolgreich; native View-Regression ergänzt. Keine Geschäftslogikänderung, kein Odoo.sh-/GUI-Abnahmenachweis, neue CI offen. [Nachweis](docs/OVERVIEW_OPTIONAL_COLUMNS_19.0.5.178.44.md).

### 12.12.2026 – 19.0.5.178.45: Artikel-Ampel und Einheits-EK in der Materialmatrix

Operative Auftrags- und Einkaufs-Gesamtstücklistenmatrix zeigt aktuelle Artikel-Ampel mit gelber Bestellgrenze in Produktreferenzeinheit sowie Angebots-/Technikmengen und drei mengen­gewichtete Netto-EK je Einheit (vier Dezimalstellen); XLSX übernimmt diese Spalten numerisch bzw. als Regeltext. Keine Ampelfreigabe durch die Anzeige, keine historische oder produktive Datenänderung. Acht isolierte lokale Prüfungen erfolgreich (vier Helper- und vier Render-/XLSX-Rundlaufprüfungen mit dem Kandidatencode); zusätzliche native Regressionen ergänzt, native Integration noch offen. Ausgang 178.44: 318 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben bestanden; native Aggregation weiterhin 7 statt 3. Neue CI, Odoo.sh und GUI offen. [Nachweis](docs/MATERIAL_MATRIX_RULE_UNIT_COST_19.0.5.178.45.md).

### 12.12.2026 – 19.0.5.178.46: Tatsächliche Projektmenge im Wareneingang

Neu gebuchte, projektgebundene Wareneingänge erhalten auf dem vorhandenen SAB-Lagerzugangsereignis einen unveränderlichen Nachweis der tatsächlich neu reservierten Projektmenge (maximal gelieferte Menge). Die operative Projektzuordnungsliste nutzt auch einen nachgewiesenen Nullwert; historisch vorhandene Listen und Lagerwerte bleiben unverändert. Zwei native Regressionen für 2 bzw. 6 bereits aus Altbestand reservierte Stück ergänzt, echte CI des Kandidaten noch offen. Elf isolierte lokale Methodenprüfungen erfolgreich; kein Odoo.sh-/GUI-Nachweis. Native Aggregation weiterhin offen (Ausgangsprobe 7 statt 3). [Nachweis](docs/RECEIPT_ASSIGNMENT_EVIDENCE_19.0.5.178.46.md).


### 12.12.2026 – 19.0.5.178.47: Retouren aus freiem und projektreserviertem Wareneingang

Ausgang 178.46: beide GitHub-Workflows success; 320 native Odoo-Tests, 5 PostgreSQL-Tests, 763 von 766 isolierten Python-Tests bestanden (3 übersprungen). Native Aggregationsprobe weiterhin 7 statt 3. Neue direkte Retouren nutzen den unveränderlichen Wareneingangssplit: nachgewiesenen freien Anteil zuerst, projektgebundenen Rest erst danach und unter Berücksichtigung vorheriger Rückgaben. Keine erneute Reservierungsfreigabe bei Wiederholung eines gebuchten Rückgabeereignisses. Lieferantenretouren sind keine Fertigungsentnahmen; neue Rückgabeentnahme ohne Projektkostenzuordnung, Projektbezug über Ursprungsbewegung und Freigabeereignis. Vorhandene Transaktionssperre auf projektgebundene native Buchungen mit Lager erweitert. Historische Buchungen bleiben unverändert, bei fehlendem Altbeleg bleibt die bisherige Zuordnungsregel bestehen. 12 isolierte Prüfungen des tatsächlichen Kandidaten-Retourencodes bestanden; zwei davon reproduzieren das Fehlverhalten der Ausgangsdatei. Zwei zusätzliche native Regressionen ergänzt; CI/GUI/Odoo.sh noch offen. [Nachweis](docs/RETURN_PROJECT_ALLOCATION_19.0.5.178.47.md).

### 12.12.2026 – 19.0.5.178.48: Native Lagerbewegungen erhalten die interne Materialzuordnung

Ausgang 178.47: 322 native Odoo-Tests, 5 PostgreSQL-Tests, beide Mindestbestandsproben und Schnelltests erfolgreich; Aggregationsdiagnose weiterhin 7 statt 3. Native Odoo-Merge-/Split-Hooks bewahren Bedarf, Projekt, Paket und Schrank; vollständige Kommissionierungsereignispaare sind bei Wiederholung terminal, widersprüchliche Paare bleiben gesperrt. 19 isolierte lokale Prüfungen bestanden, zwei neue native Regressionen ergänzt; CI/GUI/Odoo.sh des neuen Commits separat prüfen. Keine Änderung der Buchungshistorie oder Bestellaggregation. [Nachweis](docs/STOCK_MOVE_ASSIGNMENT_19.0.5.178.48.md).

### 12.12.2026 – 19.0.5.178.49 – Wareneingang in exakter Lagereinheit

Operativer Buchungsdialog verwendet die gemeinsame native Mengenberechnung in Lagereinheit statt gerundeter Verpackungsmengen; Umrechnung bei nativer Buchung, serverseitiger Identitäts-/Mengenabgleich, Restmengen-/Rechnungsprüfung und bestehende Schutzmechanismen bleiben aktiv. 25 isolierte lokale Methoden-/Regressionstests bestanden (10 neue); zwei neue native Odoo-Testfälle für Sechserpack und Meterrolle ergänzt, neue CI noch gesondert zu prüfen. Ausgangs-SHA 9b027cc3: 324 native Tests fehlerfrei, Mindestbestandsproben PASS, Aggregation weiterhin 7 statt 3. Odoo.sh/GUI nicht nachgewiesen. Keine vollständige Abnahme. Details: [Paketnachweis](docs/RECEIPT_ENTRY_STOCK_UNITS_19.0.5.178.49.md).


### 12.12.2026 – 19.0.5.178.50: Drei-Wege-Abgleich in konsistenten Einheiten und je Bestellposition

Ausgang 178.49 (e8a3f19c74c1514143753d7863048d1b6e0367ac): GitHub-Schnelltests erfolgreich (807 Python-Tests, 3 übersprungen; JavaScript erfolgreich); Community-Integration 48983222676 erfolgreich, native Logs 326 Tests ohne Fehler, fünf PostgreSQL-Tests, beide Mindestbestandsproben PASS, native Aggregationsdiagnose weiterhin 7 statt 3. Eingangsrechnung vergleicht jetzt je Bestellposition die Summe der Zeilen desselben Belegs, exakte netto empfangene Mengen in der Produktreferenzeinheit sowie rabattierten Netto-EK in der Bestelleinheit und Bestellwährung. Unterschiedliche Bestellpositionen bleiben getrennt. 10 isolierte lokale Regressionen erfolgreich, drei davon reproduzieren das Fehlverhalten der Ausgangsmethoden; zwei neue native Odoo-Testmethoden ergänzt. Neue CI und GUI/Odoo.sh noch separat prüfen. Keine Änderung historischer Buchungen. Noch keine native Bestellaggregation, kein kumulierter Abgleich über mehrere Rechnungen, keine vollständige Abnahme. Details: [Paketnachweis](docs/THREE_WAY_NATIVE_UNITS_19.0.5.178.50.md).

### 12.12.2026 – 19.0.5.178.51: Kumulativer Drei-Wege-Abgleich

Ausgang 178.50: 328 native Odoo-Tests, 5 PostgreSQL-Tests, beide Mindestbestandsproben erfolgreich; Aggregation weiterhin 7 statt 3. Operativer manueller Buchungsweg berücksichtigt andere gebuchte Rechnungen/Gutschriften je Bestellposition und gleichartige ausgewählte Entwürfe im Buchungsstapel, mit bestehendem Firma/Produkt-Transaktionszaun und erweitertem Freigabefingerprint. 11 isolierte Historienprüfungen und sechs Mengenentscheidungsfälle lokal erfolgreich, kombinierte CI- und native Regressionen ergänzt. Neue CI, alternative Buchungspfade, Paralleltest und GUI/Odoo.sh noch offen. Keine historische Änderung und keine native Aggregation. [Nachweis](docs/THREE_WAY_CUMULATIVE_19.0.5.178.51.md).

### 12.12.2026 – 19.0.5.178.52: Nativer Rechnungsbuchungseinstieg

Ausgang 178.51: 330 native Odoo-Tests, 5 PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich, separate Aggregationsdiagnose weiterhin 7 statt 3. Der vorhandene kumulative Drei-Wege-Abgleich läuft am nativen _post-Einstieg einschließlich fälliger automatischer Belege; Freigabemetadaten sind nicht direkt schreibbar. Zehn isolierte Kandidatenprüfungen erfolgreich, zwei native Regressionen ergänzt. Neue CI, Odoo.sh/GUI sowie Storno-/Entwurfsrücksetzpfade noch offen; keine historische Änderung und keine native Aggregation. [Nachweis](docs/THREE_WAY_NATIVE_POST_19.0.5.178.52.md).

### 12.12.2026 – 19.0.5.178.53: Explizite neue NTG aus ungeklärtem Altentwurf

Ausgang 178.52: beide GitHub-Workflows success; 830/833 Python-Tests (3 übersprungen), 332 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich. Separate native Aggregationsdiagnose weiterhin 7 statt 3. Neue NTG aus älterer, noch ungeklärter, nicht versendeter und nicht preisgebundener Entwurfszeile übernimmt den hinterlegten Zuschlagsfaktor in Vorschau und beim expliziten Speichern. Gelöschte/stornierte Entwürfe mit registriertem NTG-Preis belegen ihre Nummer weiterhin; neue NTG akzeptiert keine bereits vergebene Nummer. Elf isolierte Prüfungen des Kandidaten bestanden; sieben scheitern auf dem Ausgangscode (darunter auch isolierte Rechte-/Aufrufgrenzen, kein Beweis eines nativen Sicherheitsverstoßes). Drei native Regressionen ergänzt; neue CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung; gebundene Entwurfszeilen bleiben gesperrt. Keine native Bestellaggregation. [Nachweis](docs/NTG_PENDING_VERSION_19.0.5.178.53.md).


### 12.12.2026 – 19.0.5.178.54: Lieferantenidentität vor nativer Freigabe/Versand

Ausgang 178.53: beide GitHub-Workflows success; 841/844 isolierte Python-Prüfungen, 335 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich. Separate Aggregationsdiagnose weiterhin 7 statt 3. Offene native SAB-P-Bestellungen mit Materialzuordnung prüfen unmittelbar vor Freigabe und offenem Versand/Druck den aktuellen Lieferantenkontakt, den gewählten gültigen Lieferantenartikel und genau eine passende Lieferantenartikelnummer im nativen Bestelltext. Elf isolierte Kandidatenprüfungen bestanden; zwei native Regressionen ergänzt. Keine automatische Korrektur historischer Belege; neue native CI, GUI/Odoo.sh und Stammdatenparalleltest offen. Keine native Aggregation. [Nachweis](docs/NATIVE_PURCHASE_SOURCE_PREFLIGHT_19.0.5.178.54.md).


### 12.12.2026 – 19.0.5.178.55: explizite Lagerartikel im nativen Bestellentwurf

Neuer operativer Dialog für freie Lagerartikel mit tatsächlicher nativer Bestellung und Ledger-Spiegelung ausschließlich neuer gekennzeichneter direkter Zugänge/Retouren. 8 isolierte Kandidatenprüfungen erfolgreich, native End-to-End-Regression ergänzt; native CI und Odoo.sh/GUI noch offen. Keine vollständige Pflichtklassifizierung, keine Projektzusatz-/NTG- oder Aggregationsumsetzung. [Paketnachweis](docs/NATIVE_FREE_STOCK_EXTRA_19.0.5.178.55.md).


### 12.12.2026 – 19.0.5.178.56: roten Lagerzusatz-Dialog korrigieren

Ausgang 178.55: Schnelltests success; Community 49019545565 rot (0 failures, 1 error von 338 Tests: Pflichtpreis beim Öffnen des neuen Lagerzusatzdialogs nicht gesetzt). Operative Korrektur der Wizard-Initialisierung und serverseitigen Preisübernahme bei Artikelwahl, bewusste Preiseingaben bleiben erhalten. Neun lokale isolierte Methodenausschnitt-Prüfungen erfolgreich, native End-to-End-Regression erweitert. Neue CI und Odoo.sh/GUI noch offen. Keine historische Änderung und keine vollständige Abnahme. [Nachweis](docs/NATIVE_FREE_STOCK_WIZARD_PRICE_19.0.5.178.56.md).


### 12.12.2026 – 19.0.5.178.57: Materialverwendung vor Bestellfreigabe

Ausgang 178.56: Schnelltests 49024748441 und Community 49024748503 success; gelesene Logs: 866 Python-Tests (3 übersprungen), 338 native Odoo-Tests fehlerfrei, fünf PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich. Separate native Aggregationsdiagnose weiterhin 7 statt 3. Im tatsächlichen SAB-P-Materialeinkauf wird eine ungeklärte oder widersprüchliche Artikelverwendung in der Bestellzeile sichtbar und blockiert die vorhandene serverseitige Freigabeprüfung. Projektbedarf und ausdrücklich klassifizierter freier Lagerbestand sind unterscheidbar, reine Textzeilen ausgenommen. Unklassifizierte Entwurfszeilen bleiben korrigierbar; keine rückwirkende Einstufung. Sieben isolierte Kandidatenprüfungen erfolgreich, bestehende native Lagerzusatz-Regression erweitert. Neue CI und GUI/Odoo.sh noch offen. Projektzusatzdialog/NTG und vollständige Pflichtklassifizierung außerhalb des Materialeinkaufs noch offen. [Nachweis](docs/MATERIAL_USAGE_PREFLIGHT_19.0.5.178.57.md).


### 12.12.2026 – 19.0.5.178.58: Interne Projektzusätze aus dem nativen Bestellentwurf

Neue explizite Materialverwendung im Dialog Artikel ergänzen; interne Mehrkosten erzeugen über die bestehende kontrollierte Materialrevision eine zugeordnete Einzel-/Gesamtstücklistenposition, Materialanforderung und native Bestellposition im vorhandenen Entwurf. Keine Änderung der Angebots-/Technikbasis, keine automatische Nachtrags- oder Vertragsänderung. 11 isolierte Prüfungen erfolgreich; neue native Regression und CI-/Odoo.sh-/GUI-Nachweis noch offen. NTG-Auswahl ausdrücklich gesperrt bis zur Nachtragsintegration, nur exakt offene Zusatzfehlmenge und bereits zugeordnete moderne Pakete. Keine vollständige Aggregation. [Nachweis](docs/NATIVE_INTERNAL_PROJECT_EXTRA_19.0.5.178.58.md).


### 13.12.2026 – 19.0.5.178.59: technischer Nachtragsentwurf aus Zusatzbestellung

Ausgang 178.58: beide GitHub-Workflows success; 339 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben erfolgreich. Expliziter kundenabrechenbarer Projektzusatz erzeugt dieselbe zugeordnete Materialrevision und einen eindeutig verknüpften, gesperrten technischen Angebotsentwurf über die bestehende Kopierlogik. Original mit Revisionsverweis; exakte Kalkulationskomponentensuche im Entwurf. 11 isolierte Prüfungen der neuen Grenzfunktionen lokal erfolgreich; neue native Regression und CI-/Odoo.sh-/GUI-Nachweise offen. Keine kommerzielle Freigabe, keine Kalkulationsübernahme/Abrechnungsgrundlage, keine Aggregation. [Nachweis](docs/NATIVE_PURCHASE_NTG_REVIEW_19.0.5.178.59.md).

### 13.12.2026 – 19.0.5.178.60: Kontrollierte Kalkulationsübernahme im technischen Nachtragsentwurf

Ausgang 178.59: beide GitHub-Workflows success; 340 native Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsfälle erfolgreich; separate Aggregation weiterhin 7 statt 3. Eindeutiger Normalmaterialtreffer kann im richtigen kopierten Verteiler explizit als NTG mit tatsächlichem Zusatz-EK, Komponentenverhältnis, bestehender Preis-/Zeit-/Nummerierungslogik und sicherer Materialherkunft übernommen werden. 9 isolierte lokale Prüfungen erfolgreich; erweiterte native Regression und neue CI/Odoo.sh/GUI noch offen. Keine komplexen/fehlenden Treffer, kein automatisches Wiederkalkulieren alter Entwürfe, keine kaufmännische Freigabe oder revisionsübergreifende Abrechnung. [Nachweis](docs/NATIVE_PURCHASE_NTG_CALCULATION_19.0.5.178.60.md).

### 13.12.2026 – 19.0.5.178.61: NTG-Ansicht und native Regression

Ausgang 178.60: Schnelltests 49048451395 success (904 Python-Prüfungen, 3 übersprungen; JavaScript erfolgreich). Community 49048451430 rot: 0 failures, 1 error von 340 Tests, fehlendes `parent.sab_purchase_ntg_review` im Testkontext der kombinierten Angebotsansicht. Die native NTG-Materialübernahme wurde gestartet, im Log kein Fehler dieser Methode. Testkontext ergänzt, vorhandene Spaltenregression bleibt aktiv; neue native Prüfung der zusammengeführten Ansichten für normale und technische Entwürfe. Ausgewählte NTG-Artikel, Produkt, Menge, LV und NTG-Kennzeichen sowie Name kopierter Verteiler sind entsprechend bestehender serverseitiger Sperre in der Kalkulation nicht direkt editierbar. Sechs lokale isolierte XML-Attribut-/Ausdrucksprüfungen erfolgreich (keine Odoo-Registry). Neue CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine neue Abrechnungsfreigabe oder Aggregation. [Nachweis](docs/NATIVE_PURCHASE_NTG_VIEW_LOCK_19.0.5.178.61.md).

### 13.12.2026 – 19.0.5.178.62: Wirksame Einkaufs-NTG-Feldsperren

Ausgang 178.61: Schnelltests success; Community 49052879555 rot, 1 failure von 341 Tests. Spätere Schrankprodukt-View überschreibt NTG-readonly von Produkt/Menge; bestehende Schrankregel und NTG-Sperre kombiniert. LV/NTG-Picker, asynchroner Auswahlpfad und lesender RPC sind für verknüpfte Einkaufs-NTG gesperrt; native Regressionen und JS-Prüfungen erweitert. Fünf isolierte Python-Ausdruckstests und fünf JS-Assertions lokal bestanden. Neue CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine neue Abrechnungsfreigabe oder Aggregation. [Nachweis](docs/NATIVE_PURCHASE_NTG_EFFECTIVE_LOCK_19.0.5.178.62.md).


### 13.12.2026 – 19.0.5.178.63: NTG-Schlussrechnungsschutz und nativer Abschlagsassistent

Ausgang 178.62: beide GitHub-Workflows success, 341 native Odoo-Tests und 5 PostgreSQL-Tests erfolgreich, beide Mindestbestandsproben PASS, native Aggregationsdiagnose weiter 7 statt 3. Technische Entwürfe werden auch am nativen Abschlagsassistenten gesperrt; im Original sichtbarer Hinweis und tatsächlicher _post-Schutz bei Abschluss sämtlicher positiver Vertragsmengen mit ungeklärtem Einkaufs-NTG. Echte Teilentwürfe weiterhin möglich, keine zusätzliche Abschlags-/Gutschriftensperre durch die Mengenprüfung. 10 lokale isolierte Prüfungen bestanden; native Kandidaten-CI, Betrags-/Abschlagsworkflow, Parallel-/Rollen-/GUI-Nachweis und verbindliche Revisionsabrechnung offen. [Nachweis](docs/NATIVE_PURCHASE_NTG_BILLING_GUARD_19.0.5.178.63.md).


### 13.12.2026 – 19.0.5.178.64: Native NTG-Abrechnungsregression mit Buchhaltungsfixture

Ausgang 178.63: Schnelltests success; Community 49064176488 rot (0 failures, 1 error von 342 Tests), fehlendes Verkaufsjournal im aktiven Testunternehmen. Native synthetische Journal-/Kontenfixture ergänzt, Regression zusätzlich auf gemeinsame Buchung zweier Entwürfe 4+6, anschließende zulässige Teilrechnung und gesperrte Schlussrechnung erweitert. Syntax der neuen Testmethode lokal geprüft; native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine Änderung der Laufzeit-/Buchungslogik, keine neue kaufmännische Freigabe oder Aggregation. [Nachweis](docs/NATIVE_PURCHASE_NTG_BILLING_FIXTURE_19.0.5.178.64.md).


### 13.12.2026 – 19.0.5.178.65: Dokumentierte Entscheidung zur Nichtabrechnung technischer Einkaufs-NTG

Ausgang 178.64: beide GitHub-Workflows success; 342 native Tests, fünf PostgreSQL-Paralleltests und beide Mindestbestandsproben erfolgreich. Separate Aggregationsdiagnose weiterhin 7 statt 3. Vertriebsleitung kann einen konkret zugeordneten Nachtrag mit Begründung ausdrücklich nicht zur Abrechnung vorsehen. Festgeschriebener Materialstand, Bearbeiter und Datum; der ursprüngliche Auftrag bleibt unverändert. Eine unveränderte Entscheidung ist idempotent, ein späterer Zusatzbedarf bleibt separat ungeklärt. Zehn isolierte Kandidatenprüfungen erfolgreich, native E2E-Regression erweitert. Neue CI/Odoo.sh/GUI noch offen; keine genehmigte Revisionsabrechnung, keine historische oder produktive Änderung. [Nachweis](docs/NATIVE_PURCHASE_NTG_NO_BILL_19.0.5.178.65.md).

### 13.12.2026 – 19.0.5.178.66: Manuelle Nachtragskalkulation ohne eindeutigen Stammdatentreffer

Ausgang 178.65: beide GitHub-Workflows success (49074102204 / 49074102220); gelesenes Joblog 150954061866: 342 native Odoo-Tests ohne Fehler, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS, separate Aggregationsdiagnose weiterhin KNOWN_FAIL 7 statt 3. Neuer manueller Dialog im zugeordneten technischen Einkaufs-NTG für einen eindeutigen einzelnen Materialartikel: tatsächliche Menge und EK, ausdrücklich festgelegte Gesamtarbeitszeit je Einheit, neuer Kalkulationsartikel nur bei Bestätigung, Übernahme über bestehende NTG-Preis-/Nummerierungslogik. Sieben isolierte Kandidatenprüfungen erfolgreich, native End-to-End-Regression ergänzt; native CI, Odoo.sh und GUI noch separat nachweisen. Keine kaufmännische Genehmigung oder Abrechnung, keine Änderung historischer Buchungen. [Nachweis](docs/NATIVE_PURCHASE_NTG_MANUAL_19.0.5.178.66.md).


### 13.12.2026 – 19.0.5.178.67: Projektwerte ohne doppelte technische Nachtragsentwürfe

Ausgang 178.66: beide GitHub-Workflows success (49078609722 / 49078609666); ausgelesenes Community-Joblog 150968282133: 343 native Tests ohne Fehler, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS, separate Aggregationsdiagnose weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Technische Einkaufs-NTG-Entwürfe sind Kopien mit zusätzlicher Kalkulation, keine beauftragten Leistungen. Die vorhandene operative Projekt-Angebotssumme und Stundenberechnung schließt diese Entwürfe nun aus; normale Angebote und Aufträge bleiben unverändert in der Summe. Projekt-Angebotsliste zeigt Entwurfskennzeichnung, Ursprung und offenen Nachtragsstatus. Upgrade-Skript aktualisiert ausschließlich die beiden abgeleiteten Projektkennzahlen betroffener Projekte, keine Angebots-, Rechnungs-, Bestell- oder Lagerhistorie. Sieben isolierte Kandidatenprüfungen an exakt rekonstruiertem Methodenkörper und View-Fragment bestanden; sechs scheitern mit unverändertem Ausgangsmethodenkörper. Native E2E-Regression erweitert. Kandidaten-CI, Upgrade-/GUI-/Rollenabnahme, kaufmännische Genehmigung und verbindliche Revisionsabrechnung offen. [Nachweis](docs/NATIVE_PURCHASE_NTG_PROJECT_TOTALS_19.0.5.178.67.md).


### 13.12.2026 – 19.0.5.178.68: Kundenbeauftragung des zusätzlichen NTG dokumentieren

Ausgang 178.67: beide GitHub-Workflows success (49084429621 / 49084429615); ausgelesenes Community-Joblog 150986510390: 343 native Tests ohne Fehler, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS, separate Aggregationsdiagnose weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Isoliert 935 von 938 Python-Tests erfolgreich, 3 übersprungen. Neuer kaufmännischer Entscheidungsweg am technischen Entwurf: explizite Referenz der Kundenbeauftragung, Prüfung der vollständigen eindeutigen NTG-Material-/Kalkulationszuordnung, festgeschriebener zusätzlicher Netto-VK mit Herkunft, Datum und Bearbeiter; keine kopierten Altpositionen. Neue Zusatzmaterialien öffnen einen separaten Entwurf. Die dokumentierte Beauftragung ist ausdrücklich noch keine aktivierte revisionsübergreifende Rechnungsstellung; bestehende Abrechnungssperren bleiben erhalten. Neun lokale isolierte Tests des neuen Snapshot-Helfers und Python-Syntax der neuen Dateien erfolgreich; native E2E-Regression ergänzt. Keine historischen Änderungen. GitHub-Kandidaten-CI, Odoo.sh, parallele Freigabetests und GUI-Abnahme offen. [Nachweis](docs/NATIVE_PURCHASE_NTG_CUSTOMER_EVIDENCE_19.0.5.178.68.md).


### 13.12.2026 – 19.0.5.178.69: Nachtrags- und Abrechnungsübersicht am Ursprungsauftrag

Ausgang 178.68: beide GitHub-Workflows success; gelesenes Community-Joblog 151002149861: 343 native Odoo-Tests, fünf PostgreSQL-Paralleltests und beide Mindestbestandsproben erfolgreich. Separate Aggregationsdiagnose weiterhin 7 statt 3. Neue operative lesende Übersicht in Technische Nachträge: dokumentierte Zusatzwerte ohne kopierte Altpositionen, Material-/Kalkulationsabweichung, offene Nachträge, eindeutig verknüpfte sichtbare gebuchte Netto-Rechnungszeilen inkl. Gutschriften/Abschlagsverrechnung. Keine Aktivierung der Abrechnung; keine Änderung historischer Belege. 12 isolierte Helper-Prüfungen erfolgreich, bestehende native E2E-Regressionen erweitert, neue CI/Odoo.sh/GUI noch offen. [Nachweis](docs/NATIVE_PURCHASE_NTG_OVERVIEW_19.0.5.178.69.md).


### 13.12.2026 – 19.0.5.178.70: Dokumentierter NTG mit aktuellem Einkaufsbedarf abgleichen

Ausgang 178.69: 343 native Tests ohne Fehler, 956/959 Python (3 übersprungen), fünf PostgreSQL-Paralleltests und beide Mindestbestandsproben erfolgreich. Separate Aggregation weiterhin 7 statt 3. Gemeinsamer Bedarfsabgleich vor kaufmännischer Entscheidung, im aktuellen Nachtragsstatus und bei Wiederholung; Abweichung zeigt Warnung, schließt Wert aus der aktuellen Summe aus und verhindert scheinbar erfolgreiche Wiederholungsentscheidung. Sieben isolierte Kandidatenprüfungen erfolgreich, native Regression ergänzt; neue CI, Odoo.sh/GUI noch offen. Keine Aktivierung der revisionsübergreifenden Abrechnung. [Nachweis](docs/NATIVE_PURCHASE_NTG_REQUIREMENT_ALIGNMENT_19.0.5.178.70.md).


### 13.12.2026 – 19.0.5.178.71: Technische Sammelbearbeitung aus der Artikelmatrix

Ausgang 178.70 (aab61cb386ba2badc7641ff1442fde23ae397f38): beide GitHub-Workflows success (49106275328 / 49106275406); gelesene Logs: 964 von 967 Python-Prüfungen (3 übersprungen), 343 native Odoo-Tests, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsprüfungen erfolgreich. Separate native Aggregation unverändert 7 statt 3 (Fehler). Operativer Matrix-Link öffnet alle aktuell bearbeitbaren technischen Zuordnungen desselben Artikels in mindestens zwei Verteilern; native Mehrfachauswahl für Menge je Zuordnung, EK und Bemerkung, bestehender Einzelpositionseditor für Identitätsänderungen. Kein automatischer Sammelaustausch, keine Änderung historischer Belege. Sechs lokale isolierte Selektor-/Render-Prüfungen und vier JS-Selektorprüfungen erfolgreich; neue CI/GUI offen. [Nachweis](docs/NATIVE_MATRIX_TECHNICAL_BULK_19.0.5.178.71.md).

### 13.12.2026 – 19.0.5.178.72: Deterministische technische Matrix-Auswahl

Ausgang 178.71 (ae2fcd576cec7a717999c7f880450f6d3ce283c8): Schnelltests 49111586946 erfolgreich (965/968 Python, 3 übersprungen; 75 JS); native Integration 49111586937 fehlgeschlagen (gelesener Job 151072374039: 1 failed, 0 error(s) of 344 tests). Der neue Matrix-Test verglich dieselbe ID-Menge in unterschiedlicher Reihenfolge. Gemeinsamer Action-Builder liefert nun sortierte IDs ohne Änderung der Auswahlmenge oder Rechte. Native Regression prüft die tatsächliche Domain und umgekehrte Reihenfolge; Mengen-/EK-/Audit-/Baseline-Prüfungen unverändert. Fünf isolierte Methodenkörperprüfungen erfolgreich (zuvor sechs fehlerhafte Assertions/Subtests). Neue CI und Odoo.sh/GUI noch offen; keine Änderungen an Buchungen oder Produktivdaten. [Nachweis](docs/NATIVE_MATRIX_TECHNICAL_SCOPE_19.0.5.178.72.md).


### 13.12.2026 – 19.0.5.178.73: Technischer Sammelaustausch aus Materialmatrix

Ausgang 178.72 (2fe02b051c6fc134ea5a80332415cb73694b2f9f): Schnelltests 49118096981 und native CI 49118096926 success; 970/973 Python (3 übersprungen), 75 JS, 344 native Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsproben erfolgreich. Separate Aggregation weiterhin 7 statt 3. Neue explizite Mehrfachauswahl mit Austauschdialog, aktuellem Preisvorschlag, Pflicht-EK/Grund, unveränderlichen Mengen/Zuordnungen und Angebotsbasis; alte Lieferanten-/Legacy-Identität wird entfernt. Sperre bei veralteter Auswahl, anderer Einheit und fehlender Rolle. Fünf isolierte Kandidatenprüfungen erfolgreich; neue native Regression, CI/Odoo.sh/GUI noch offen. [Nachweis](docs/NATIVE_MATRIX_TECHNICAL_REPLACE_19.0.5.178.73.md).


### 13.12.2026 – 19.0.5.178.74: Technische Sammelentfernung und EK-Vorschau

Ausgang 178.73 (dce65ac9a9444b5c4dd7bf502c336639d4b7f4fa): Schnelltests 49124440764 und Community 49124440778 success. Gelesene Logs: 975/978 Python (3 übersprungen), 75 JS, 345 native Odoo-Tests, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben. Separate native Aggregation unverändert 7 statt 3. Technische Sammelentfernung ausgewählter, noch bearbeitbarer Zuordnungen mit ausdrücklicher Bestätigung, Pflichtgrund, aktueller Ausgangsauswahl, normalen Löschrechten und bestehendem Audit je Verteiler. Gemeinsame EK-Vorschau für Austausch/Entfernung zeigt ausgewählte Mengen und vorher/nachher/Differenz, unbekannte Preise ausdrücklich statt Nullpreisannahme. Zwölf lokale isolierte Prüfungen des neuen Methodenkörpers erfolgreich; neue native Regression ergänzt, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung. [Nachweis](docs/NATIVE_MATRIX_TECHNICAL_REMOVE_19.0.5.178.74.md).


### 13.12.2026 – 19.0.5.178.75: Einkaufs-Matrixzelle direkt und verbindlich je Verteiler bearbeiten

Ausgang 178.74 (4770bd31b6d78dc42835eb1e7216d78ffeecbb4f): Schnelltests 49130705535 und Community 49130705601 success; 987/990 Python, 75 JS, 346 native Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsproben. Native Aggregation weiterhin 7 statt 3. Neue direkte Einkaufs-Zellaktion öffnet bestehenden Änderungsdialog mit unveränderlichem Verteilerumfang, vollständigem Paket-Fingerprint und Kostenvergleich; kein zusätzlicher technischer Freigabeschritt. Native Regressionen erweitert, neue CI und GUI/Odoo.sh noch offen. [Nachweis](docs/NATIVE_MATRIX_PURCHASE_CABINET_19.0.5.178.75.md).


### 13.12.2026 – 19.0.5.178.76: unbekannte EK in der Einkaufs-Matrixbearbeitung

Operative Korrektur der Schrank-/Positions-/Projektvorschau: fehlender EK bei positiver aktiver Menge wird nicht als Einsparung angezeigt; bekannte Teilbeträge bleiben sichtbar, davon abhängige Deltas sind nicht erfasst. Kompakte Beträge und Deltas im Einkaufsdialog bei unvollständigen Preisen ausgeblendet. Keine Änderung der Buchungslogik, historischen Referenzen oder Freigaben. Sechs lokale isolierte Prüfungen bestanden, neue native Regression ergänzt. Native Kandidaten- und GUI-Abnahme offen. Ausgang 178.75: native Community-Integration erfolgreich; gesonderte Aggregationsprobe weiterhin 7 statt 3. Details: [Paketnachweis](docs/NATIVE_MATRIX_PURCHASE_UNKNOWN_EK_19.0.5.178.76.md).


### 13.12.2026 – 19.0.5.178.77: unabhängiger Wareneingangsabgleich auch bei gleicher Einheit

Ausgang 178.76 (`9eadb653c229a0b03e101a3fbaf4ff1969a70a2e`): GitHub-Schnelltests 49143155984 und Community 49143155976 success; 994/997 isolierte Python-Prüfungen (3 übersprungen), 347 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Die operative direkte Liefermengenerfassung prüft bei identischer Bestell- und Lagereinheit jetzt ebenfalls die tatsächlich abgeschlossenen zählenden Lagerbewegungen statt die gerundete Empfangsanzeige mit sich selbst abzugleichen. Falsche Artikel und nicht endliche/negative Bewegungsmengen werden abgewiesen. Neun lokale isolierte Methodenkörperprüfungen erfolgreich (Ausgang: neun fehlgeschlagene Assertions/Subtests). Native Regression mit echter Teil-/Restbuchung und Fehler-Injektion in den lesenden Bewegungsresolver erweitert; Kandidaten-CI, Odoo.sh und GUI offen. Keine historische oder produktive Datenänderung; keine operative Bestellaggregation. [Nachweis](docs/NATIVE_RECEIPT_EXACT_HISTORY_19.0.5.178.77.md).


### 13.12.2026 – 19.0.5.178.78: Materialmatrix-Excel und Druckeinstellungen

Ausgang 178.77 (d488a27af56d5a37bcae4ef18042dd29758f9403): beide GitHub-Workflows success; 1001/1004 Python, 76 JS, 347 native Odoo-Tests, fünf PostgreSQL-Paralleltests und zwei Mindestbestandsproben. Gesonderte native Aggregationsprobe weiterhin 7 statt 3. Neue operative Exportkorrektur: technischer Sammelaktionslink nicht mehr Teil des Artikeltexts; Materialblatt druckt in normaler Skalierung über mehrere horizontale Seiten mit wiederholter Artikelidentität. Zwei reproduzierte Ausgangsfehler, sechs lokale XLSX-Tests auf Kandidat bestanden; drei vormals übersprungene Browser-Layouttests des Ausgangsstands lokal bestanden. Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung. [Nachweis](docs/MATERIAL_MATRIX_EXPORT_PRINT_19.0.5.178.78.md).


### 13.12.2026 – 19.0.5.178.79: Wareneingang mehrerer direkter Restbewegungen derselben Materialzuordnung

Ausgang 178.78 (98d086ee11d22efac678af0258c00608096ddd87): Schnelltests 49156268803 und Community 49156268799 success; 1003/1006 isolierte Python-Prüfungen, 347 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS; getrennte native Aggregation weiterhin 7 statt 3. Operativer Sammeldialog verarbeitet mehrere eindeutig zugeordnete offene native Bewegungen einer Bestellposition, ohne mehrere Eingabezeilen oder historische Buchungsänderung. Mengenverteilung in Lagereinheit, Snapshot und bestehende Transaktionsprüfungen; 11 lokale Helper-Regressionen, zusätzliche native Regression, Kandidaten-CI und GUI/Odoo.sh noch offen. Unterschiedliche Materialzuordnungen und Überlieferung über mehrere Bewegungen bleiben nativ separat zu prüfen. [Nachweis](docs/NATIVE_RECEIPT_MULTIPLE_MOVES_19.0.5.178.79.md).

### 19.0.5.178.80 – Direkte Wareneingangszuordnung absichern

Ausgang 178.79: 348 native Tests, 1017 Python-Tests (3 übersprungen), PostgreSQL 5 Tests und beide Mindestbestandsproben erfolgreich. Separate Aggregationsprobe weiterhin 7 statt 3. Gemeinsamer Validator am operativen Wareneingangsdialog und nativen direkten Buchungspunkt prüft auch Einzelbewegungen auf vollständige Übereinstimmung von Bestellposition und Materialzuordnung. Kein historischer Eingriff; 11 lokale isolierte Prüfungen bestanden, neue native Regression ergänzt. Kandidaten-CI, Odoo.sh/GUI und Mehrfachallokation offen. [Nachweis](docs/NATIVE_DIRECT_RECEIPT_ASSIGNMENT_19.0.5.178.80.md).


### 13.12.2026 – 19.0.5.178.81: Keine stille Lagerhistorienkorrektur bei Modulupgrade

Ausgang 178.80 (2c62d29fb69edf7dc04d71f7feffb5c179b1cd0a): Schnelltests 49168696404 und Community 49168697092 success; gelesene Logs 1025/1028 Python (3 übersprungen), 349 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Aggregation weiterhin 7 statt 3. Der tatsächlich vorhandene stock.move.init-Hook schrieb bei Registry-Initialisierung fehlende Zuordnungen aus dem heutigen Bestellbedarf ohne Status-/Firmengrenze nach. Dieser automatische Schreibpfad entfällt. Neue Bewegungen behalten ihre vorhandenen Vorbereitungs-/Split-Hooks; unklare Altdaten werden nicht automatisch repariert. Zwei isolierte lokale Methodenausschnitt-Prüfungen (Ausgangs-SQL und Kandidat ohne SQL) erfolgreich; echte synthetische Odoo-Regression für abgeschlossene und offene Restbewegung ergänzt, Kandidaten-CI noch offen. Keine historische oder produktive Datenänderung durch diesen Lauf. Siehe [Nachweis](docs/STOCK_MOVE_UPGRADE_HISTORY_GUARD_19.0.5.178.81.md).


### 14.12.2026 – 19.0.5.178.82: Lieferantenretoure an nachgewiesenen Wareneingang binden

Ausgang 178.81 (12a270a28aa589a1a4faa6f36b7dc87cbd55e063): Schnelltests 49174286511 und Community 49174286499 success; Logs 1026/1029 Python (3 übersprungen), 350 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Der native Retourenassistent leitete eine fehlende historische Materialzuordnung aus dem heutigen Bestellpositionslink ab; der native Buchungseinstieg prüfte die vier Zuordnungsfelder nicht vollständig. Beide operativen Pfade prüfen jetzt die belegte direkte Herkunft und sperren widersprüchliche Zuordnungen. 12 isolierte Prüfungen bestanden; zwei Verhaltensregressionen scheitern auf dem Ausgangscode. Bestehende native Retouren-/Restlieferungsregression mit synthetischer Fehler-Injektion erweitert. Kandidaten-CI und Odoo.sh/GUI noch offen; keine historische oder produktive Datenänderung, keine native Aggregation. [Nachweis](docs/NATIVE_SUPPLIER_RETURN_ORIGIN_19.0.5.178.82.md).

### 14.12.2026 – 19.0.5.178.83: Projektmaterial über mehrere Kundenaufträge

Ausgang 178.82 (e51bcb16a718e2dc93ac0e3e565a1c4fd6e8a50c): Schnelltests 49181166790 und Community 49181166827 success; gelesene Logs: 1038/1041 isolierte Python-Prüfungen (3 übersprungen), 350 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsdiagnose weiterhin 7 statt 3. Die bestehende projektweite Bevorzugung moderner Beschaffungspakete blendete Gesamtstücklistenbedarf anderer Kundenaufträge desselben Projekts aus. Auswahl nun je Kundenauftrag; aktuelle Projektkennzahlen und Material-Drilldown benutzen denselben Selektor. Keine Doppelzählung der Gesamtstückliste desselben Auftrags, keine stornierten/optionalen Positionen. Fünf isolierte Methodenkörperprüfungen erfolgreich (zwei scheitern auf dem Ausgangscode); native synthetische Regression ergänzt und deren Syntax lokal geprüft. Kandidaten-CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung; keine native Bestellaggregation. [Nachweis](docs/PROJECT_PROCUREMENT_ORDER_SCOPE_19.0.5.178.83.md).

### 14.12.2026 – 19.0.5.178.84: Physische Materialvollständigkeit bei fehlendem EK

Ausgang 178.83 (`b34f7c3e07313f95beb42c45066f44ce440c781e`): Schnelltests 49188170722 und Community 49188170766 success, 1046 isolierte Python-Tests (3 übersprungen), 351 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Bestellaggregationsprobe weiterhin 7 statt 3. Gemeinsame operative Projekt-/Paket-/Stücklistenregel verhindert 100 % trotz fehlenden Null-EK-Artikels und vermeidet eine falsche Vollständigkeit bei gerundet 100 %. Zwölf lokale isolierte Tests erfolgreich (neun Rechentests, drei Projekt-Methodentests; zwei Fehler auf dem Ausgangscode reproduziert); native Regression ergänzt, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung; keine native Aggregation. [Nachweis](docs/PROCUREMENT_PHYSICAL_PROGRESS_19.0.5.178.84.md).

### 14.12.2026 – 19.0.5.178.85: Einheitensicherheit bei nativer Bestellerzeugung und Freigabe

Ausgang 178.84 (`5aeac3ad3e9a471a3cd9df225326580d74431758`): Schnelltests 49195032692 und Community 49195032601 success, gelesene Logs 1058 Python (3 übersprungen), 352 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Gesamte Bedarfsauswahl vor Produkt-UoM-Synchronisation geprüft, anschließende vollständige Kontrolle im Savepoint; keine automatische Änderung einer Referenzeinheit bei vorhandenen Bestellpositionen oder Lagerbewegungen einer Variante. Freigabe und Versand prüfen aktuelle Lieferanten-/Bedarfseinheit. 21 isolierte lokale Tests erfolgreich; zwei alte Fehlverhalten reproduziert, zwei native Regressionen ergänzt. Kandidaten-CI, Odoo.sh und GUI offen. Keine historische oder produktive Datenänderung und keine operative Aggregation. [Nachweis](docs/NATIVE_PURCHASE_UOM_SELECTION_19.0.5.178.85.md).


### 14.12.2026 – 19.0.5.178.86: Native Historie unterhalb des Formulars

Ausgang 178.85 (`280d7acc42c846c229fb5a323b5f1a525cf666e9`): Schnelltests 49202048501 und Community 49202048512 success; gelesene Logs 1068 Python (3 übersprungen), 354 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Der bisher vollständig ausgeblendete native Nachrichtenbereich erhält einen standardmäßig geschlossenen, aufklappbaren Abschnitt unter dem Formular. Vier lokale isolierte Prüfungen einschließlich drei Chromium-Methoden bestanden (nachgebauter nativer Compiler-DOM, keine echte OWL/Odoo-Session). Native Asset-/GUI-/Rollenabnahme noch offen. Keine historische oder produktive Datenänderung; keine Bestellaggregation. [Nachweis](docs/NATIVE_FORM_HISTORY_19.0.5.178.86.md).


### 14.12.2026 – 19.0.5.178.87: Kompatible freie Lagerzusätze im nativen Bestellentwurf bündeln

Ausgang 178.86 (`487b7900c995f43ed3a1ff062dc7bebb28d7c0d5`): Schnelltests 49208253764 und Community 49208253745 success; gelesene Logs 1072 Python (6 übersprungen), 354 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3. Tatsächlicher Zusatzartikelwizard bündelt ausschließlich neue, kompatible freie Lagerpositionen in genau einer bestehenden nativen Entwurfszeile. Gleicher Artikel, Lieferantenartikel, UoM, Preis, Rabatt, Text, Steuer-/Geschäftskonditionen und Lieferkalendertag; vorhandener genauer Termin und Beträge bleiben erhalten. Keine Aggregation von Projektmaterial, historischen, bereits gebuchten oder mehrdeutigen Positionen. Sechs isolierte lokale Regressionen erfolgreich; native Bestell-/Wareneingangs-/Retourenregression erweitert, Kandidaten-CI und Odoo.sh/GUI noch offen. [Nachweis](docs/NATIVE_FREE_STOCK_AGGREGATION_19.0.5.178.87.md).


### 14.12.2026 – 19.0.5.178.88: Eindeutige Rechnungspositionsherkunft bei offenen NTG

Ausgang 178.87 (`d971a9be0080b27f9f114b1a9d8018052090fb0c`): Schnelltests 49215318187 und Community 49215318213 success; gelesene Logs 1078 Python (6 übersprungen), 354 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3. Der native NTG-Buchungsschutz weist mehrdeutige mengenbezogene Rechnungs-/Gutschriftenlinks ab und prüft sämtliche positiven Vertragspositionen statt früh beim ersten Teilrest abzubrechen. 13 lokale isolierte Methodenkörperprüfungen erfolgreich (vier scheitern auf dem Ausgangscode); native Regression erweitert. Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung und noch keine revisionsübergreifende Fakturierung. [Nachweis](docs/PURCHASE_NTG_INVOICE_LINE_IDENTITY_19.0.5.178.88.md).


### 14.12.2026 – 19.0.5.178.89: Mengen- und Herkunftsprüfung bei offener NTG-Abrechnung

Ausgang 178.88 (`38f8201a79d2899b064893376587086293b1a551`): Schnelltests 49223129917 und Community 49223129985 success; gelesene Logs 1083 Python (6 übersprungen), 354 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben ohne Fehler. Separate Projektaggregationsprobe weiterhin 7 statt 3. Der vorhandene native Rechnungsbuchungsschutz prüft bei offenen technischen Nachträgen zusätzlich die eindeutige Artikel-, Firmen- und Währungsidentität, nichtnegative endliche Rechnungs-/Umrechnungsmengen und die Vermeidung neuer Übermengen je positiver Vertragsposition, auch wenn weitere Positionen offen sind. 14 lokal isolierte Prüfungen der geänderten Methodenkörper bestanden (Ausgang sieben Fehlschläge und ein Fehler). Native Mehrpositionsregression erweitert; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung und noch keine revisionsübergreifende Fakturierung. [Nachweis](docs/PURCHASE_NTG_INVOICE_QUANTITY_SCOPE_19.0.5.178.89.md).

### 14.12.2026 – 19.0.5.178.90: Artikel-EK je Verteiler in beiden operativen Materialmatrizen und im Excel-Export

Ausgang 178.89 (6f80292193d2f63da0320476b97b3e748978f952): Schnelltests 49230550009 und Community 49230549985 success; gelesene Logs: 1089 isolierte Python-Prüfungen (6 übersprungen), 354 native Tests, 5 PostgreSQL-Paralleltests, 2 Mindestbestandsproben ohne Fehler. Separate native Aggregationsdiagnose bleibt 7 statt 3 (Job 151453223239). Die neue Detailtabelle zeigt Original-, Technik- und aktuelle Menge sowie Netto-EK und beide Abweichungen je Artikel/Verteiler. Historische Artikel bleiben bei Austausch sichtbar, optionale/unzugeordnete Mengen getrennt, unbekannte Preise oder Referenzen als Nicht erfasst. Verwendet dieselben bereits zugriffsgeprüften Daten, keine Datenänderung. Acht isolierte Kandidatenprüfungen einschließlich echtem XLSX-Roundtrip bestanden (lokal Originalexport und extrahierte unveränderte Matrix-/Preisfunktionen); zwei bestehende native Regressionen erweitert, Kandidaten-CI und GUI/Odoo.sh noch offen. [Nachweis](docs/MATERIAL_MATRIX_ARTICLE_CABINET_COSTS_19.0.5.178.90.md).


### 14.12.2026 – 19.0.5.178.91: Angebotsregisterfolge und native CI-Abdeckung

Korrigiert den vom Auftraggeber übermittelten Odoo.sh-Testfehler Build 43972927: technische Nachträge hinter Kalkulation und Materialkalkulation, ohne Inhaltsänderung. Bestehende native View-Regression erweitert und in Community-Pflichtumfang aufgenommen; isolierte Quellstrukturprüfung ergänzt. Ausgangs-CI grün, Kandidaten-CI/Odoo.sh/GUI offen. Aggregationsdiagnose weiterhin 7 statt 3. [Nachweis](docs/OFFER_WORKSPACE_TAB_ORDER_19.0.5.178.91.md).


## 14.12.2026 – 19.0.5.178.92: Materialmatrix mit beiden prozentualen EK-Abweichungen

Ausgang 229b30b7ec9bb88d6876985abcb6f79ea8df9b7d (178.91). Community 49247221452: 360 native Tests ohne Fehler, einschließlich der korrigierten Angebotsregisterfolge; 5 PostgreSQL-Prüfungen und 2 Mindestbestandsproben PASS. Schnelltests 49247221459: 1098 Python-Prüfungen, 6 übersprungen; JavaScript erfolgreich. Separate native Projektaggregationsprobe weiterhin 7 statt 3 (Job 151508040598). Die operative Matrix in Auftrag und Beschaffungspaket zeigt zusätzlich zu den unveränderten EUR-Deltas beide Prozentabweichungen je Artikel, Verteiler und Gesamtumfang; Detail je Artikel/Verteiler ebenfalls. Nullbasis ohne Prozent, unbekannte Preise bleiben unbekannt. Excel exportiert Prozentwerte numerisch mit eigener Formatierung, nicht als Text oder Formel; Mengen- und EUR-Spalten bleiben erhalten. Nur Präsentation, keine Datenmutation oder neue Freigabelogik. Regressionen ergänzt; Kandidaten-CI und Odoo.sh/GUI noch offen. [Paketnachweis](docs/MATERIAL_MATRIX_PERCENT_19.0.5.178.92.md).


### 14.12.2026 – 19.0.5.178.93: verifizierte Bestellbezüge in der Materialmatrix

Ausgang 178.92: beide GitHub-Workflows success; 360 native Tests ohne Fehler, 1101 isolierte Python-Prüfungen (6 übersprungen), 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3. Beide Live-Matrizen weisen inkonsistente aktive Bestellbezüge (fremder Bedarf/Artikel, Textzeile, unvereinbare Einheit) ausdrücklich als unvollständig aus; falsche Null-Fehlmengen werden nicht bestätigt, gültige übrige Bezüge bleiben erhalten. Sieben lokale isolierte Prüfungen erfolgreich (vier Fehlschläge auf Ausgang); native Regression erweitert, Kandidaten-CI und Odoo.sh/GUI offen. Keine historische oder produktive Datenänderung. [Nachweis](docs/MATRIX_NATIVE_LINK_INTEGRITY_19.0.5.178.93.md).


### 14.12.2026 – 19.0.5.178.94: Projektbeschaffung mit überprüften Bestellbezügen und Bedarfseinheiten

Ausgang 178.93 (`579f0dbd2ce87d69088921fc2879192ec8fe32b7`): Schnelltests 49269379543 success (1108 Python-Prüfungen, 6 übersprungen; JavaScript success), Community 49269379571 success (360 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS); separate Aggregationsprobe weiterhin 7 statt 3 (Job 151583381539). Projektübersicht und Projektmaterialliste zählen inkonsistente aktive Bestellbezüge nicht mehr als gesicherte Beschaffung; sichtbarer Prüfhinweis, Bestellt/Geliefert in Bedarfseinheiten statt roher Bestelleinheit. Bei storniertem nativem Bezug bleibt ein vorhandener gültiger Altbezug maßgeblich. Zehn lokal isolierte Prüfungen der neuen Methodenkörper mit Doppeln bestanden; native synthetische Regression ergänzt. Keine historische oder produktive Datenmutation. Kandidaten-CI, Odoo.sh/GUI noch offen. Keine operative Projektaggregation. [Nachweis](docs/PROJECT_NATIVE_PROGRESS_INTEGRITY_19.0.5.178.94.md).


### 14.12.2026 – 19.0.5.178.95: Lagerzusätze beim Zusammenführen offener Bestellvorschläge

Ausgang 178.94 (`414fda7642553ce1b16fb276630b97b5743fda0c`): Schnelltests 49279853103 success (1118 Python-Prüfungen, 6 übersprungen; JavaScript success), Community 49279853107 success (361 native Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS). Separate Projektaggregationsprobe weiterhin 7 statt 3 (Job 151619535660). Die bestehende Lieferanten-Sammelaktion scheiterte laut Quellcode bei Lagerzusätzen an der Artikelidentitätssperre. Sie verschiebt diese nun ausschließlich serverseitig unter den vorhandenen Bestellkopfsperren zwischen kompatiblen, unversendeten Entwürfen; identische Lagerzeilen mit exakt gleichem Lieferzeitpunkt werden bei unveränderten Konditionen und Beträgen zusammengeführt. Abweichende Zeilen bleiben getrennt. Neun isolierte Kandidatenprüfungen erfolgreich, native Bestell-/Wareneingangs-/Retourenregression erweitert, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Datenmutation; keine operative Mehrfachzuordnung von Projektbedarfen. [Nachweis](docs/NATIVE_FREE_STOCK_DRAFT_MERGE_19.0.5.178.95.md).


### 14.12.2026 – 19.0.5.178.96: konsistente Lieferantenkandidaten im Bestell- und Zuordnungsdialog

Ausgang 178.95 (`573ee40ac7b7086bc816f73d9905b4af4fcfe3cd`): beide CI-Läufe success; Community-Log 361 native Tests ohne Fehler, beide Mindestbestandsproben PASS, separate Projektaggregation weiterhin 7 statt 3. Native Bestellauswahl, Zuordnung und Kostenprüfung nutzen denselben Kandidatenfilter; inaktive/fremde Lieferantenkontakte, unbrauchbare Artikelnummern und falsche Referenzeinheiten werden nicht mehr als verfügbare Lieferanten gewertet. Acht isolierte lokale Prüfungen erfolgreich, zwei native Regressionen ergänzt. Kandidaten-CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine operative Projektaggregation. [Nachweis](docs/SUPPLIER_SELECTION_ELIGIBILITY_19.0.5.178.96.md).


### 14.12.2026 – 19.0.5.178.97: native Wareneingangsbuchung ohne automatische Eingangsrechnung

Ausgang 178.96 (afcba4c9c103e0ec4a10d4e12f49955c00ab0771): beide GitHub-Workflows success; 1135 isolierte Python-Prüfungen (6 übersprungen), 363 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3. Neue serverseitige aufruflokale Sperre gegen Rechnungs-/Gutschriftenerzeugung während nativer SAB-P-Lieferanteneingänge (button_validate und _action_done), einschließlich direkter ORM-Anlage und Bestellaktion, ohne Bestandsbewertungsbuchungen oder separate Rechnungsaktionen zu sperren. Acht isolierte Kandidatenprüfungen erfolgreich, eine native Regression ergänzt; neue CI, Enterprise-Bewertungs-/GUI-Abnahme offen. Keine historische oder produktive Datenänderung, keine operative Projektaggregation. [Nachweis](docs/NATIVE_RECEIPT_BILL_BOUNDARY_19.0.5.178.97.md).


### 14.12.2026 – 19.0.5.178.98: tatsächliche Liefermenge statt gerundetem Verpackungsstatus

Ausgang 178.97 (`40a846499f3a3b1176e16004631b24fa21bca9e2`): beide CI-Läufe success (49315207502 / 49315207430); 1143 isolierte Python-Prüfungen, davon 6 übersprungen; 364 native Odoo-Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Projektaggregationsprobe weiterhin 7 statt 3 (Job 151743222211). Die beiden operativen nativen Buchungsgrenzen und die Materialstatusanzeige nutzen nun dieselbe verifizierte, ungerundete Umrechnung abgeschlossener Bewegungen in die Bedarfseinheit. Ein gerundeter voller Pack darf einen tatsächlichen Restbedarf nicht als geliefert markieren. Ungültige Zuordnungen bestätigen keinen Lieferfortschritt; keine historische Reparatur. Zehn lokale isolierte Kandidatenprüfungen erfolgreich (Modelldoppel, keine Odoo-Laufzeit), eine native Regression mit 250er Pack, 249/1 Stück und Retoure ergänzt; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine operative Projektaggregation. [Nachweis](docs/NATIVE_RECEIPT_EXACT_STATUS_19.0.5.178.98.md).


### 14.12.2026 – unabhängiger E2E-Abnahmenachweis Bestellaggregation (Modul 19.0.5.178.98 unverändert)

Ausgang `39724cb0dac0b9cfeba27393c33d86aebb274952`: Schnelltests und reguläre Community-Integration success (365 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsprüfungen); separate Aggregationsprobe weiterhin 7 statt 3. Die bestehende synthetische Aggregationsprobe fordert jetzt vor der abschließenden Zeilenzahlprüfung auch die tatsächliche Teil-/Restlieferung, bedarfsgerechte Retoure, Wiederherstellung, Ersatzlieferung und separate Eingangsrechnung mit exakten Bestell-, Projekt- und Lagermengen. Sieben isolierte Logprüfertests bestanden; Syntax des neuen Methodenausschnitts geprüft. Kein operativer Modellumbau, keine historische oder produktive Änderung. Native Kandidaten-CI und Odoo.sh/GUI noch offen. [Nachweis](docs/NATIVE_AGGREGATION_E2E_GATE_2026-12-14.md).


### 14.12.2026 – 19.0.5.178.99: native Entwurfszusammenführung ohne unbeabsichtigte Neuberechnung

Ausgang `c35ae727770a969c875bd8c6f31a5b6501d76a6e`: Schnelltests success, Community failure (49340234285, Job 151833164291; 0 failed, 1 error of 365). Freie Lagerzeile scheitert an Konditionsvergleich beim Wechsel des Bestellkopfs. Kandidat nutzt die native Odoo-19-Berechnungsgrenze nur für die private Relokation; vollständiger Vergleich und Rollback bleiben erhalten. 12 isolierte Relokationsprüfungen plus 4 gezielte Modelldoppelprüfungen bestanden; nativen End-to-End-Test präzisiert, Kandidaten-CI und Odoo.sh/GUI offen. Keine historische oder produktive Änderung, keine operative Projektaggregation. [Nachweis](docs/NATIVE_FREE_STOCK_RELOCATION_RECOMPUTE_19.0.5.178.99.md).


### 14.12.2026 – 19.0.5.178.100: NTG-Nichtabrechnung und Rechnungsassistent

Ausgang `671ffe7e15590b1c91c484f49f6d0c8d160367fb`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS). Separate native Aggregationsprobe erreicht den E2E-Lager-/Rechnungsweg, scheitert weiter mit 7 statt 3. Abweichende bzw. nur einseitig entfernte physische NTG-Einzelstücklistenzeilen halten die kaufmännische Klärung offen; bestehende Entscheidungen bleiben nur bei übereinstimmendem Umfang wirksam. Nativer Rechnungsassistent warnt vor technischen Entwürfen bzw. offener Nachtragsabrechnung, zulässige Teil-/Abschlagsentwürfe unverändert. Neun lokale isolierte Kandidatenprüfungen erfolgreich, zwei native Methoden erweitert; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine operative Projektaggregation oder vollständige revisionsübergreifende Abrechnung. [Nachweis](docs/NATIVE_PURCHASE_NTG_SCOPE_WARNING_19.0.5.178.100.md).


### 14.12.2026 – 19.0.5.178.101: Rechnungsassistent mit expliziter Vertriebssicht

Ausgang `659f08331835fc247a64e5c6b3df8cb1617b8948`: Schnelltests 49366402691 success, Community 49366402678 failure (Job 151927141203, 0 failed, 1 error of 365). Tatsächlicher Fehler: AccountTestInvoicingCommon-Benutzer hat keine native Create-ACL für sale.advance.payment.inv; neue Warnungsregression brach vor fachlicher Prüfung ab. Odoo-19-Quellcode bestätigt Wizard-ACL für sales_team.group_sale_salesman und nativen Footer create_invoices. Neuer synthetischer Vertriebsbenutzer für die Wizardprüfung, unveränderte Buchungsrolle; keine ACL-Erweiterung. In technischen NTG-Entwürfen wird der native Erstellungsbutton zusätzlich zur bestehenden serverseitigen Sperre ausgeblendet; bestehende Unsichtbarkeitsregeln bleiben additiv, offene NTG am Original sperren nicht die Entwurfserstellung. Native Regression prüft die effektive View und direkte reguläre/fixe/prozentuale Rechnungsaktionen auf dem technischen Entwurf ohne neue Zeilen oder Rechnungen. Lokal: Syntax des geänderten Testausschnitts und 8 isolierte Sichtbarkeitsfälle + 2 Abbrechen-Prüfungen mit synthetischem XML erfolgreich, keine Odoo-View-Engine. Neue CI und GUI/Odoo.sh noch offen. Keine historische oder produktive Datenänderung, keine operative Projektaggregation oder vollständige revisionsübergreifende Abrechnung. [Nachweis](docs/NATIVE_NTG_INVOICE_WIZARD_ROLE_19.0.5.178.101.md).


### 14.12.2026 – 19.0.5.178.102: Konditionsschutz bei Projekt-Bestellentwurfszusammenführung

Ausgang `07d7a55ddbe45693b1b465eff06ff9227d3a89d2`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests; 5 PostgreSQL-Prüfungen; 2 Mindestbestandsproben PASS). Separate native Aggregationsprobe weiterhin 7 statt 3. Der operative Zusammenführungsweg schützt jetzt auch Nicht-Lagerzusatzzeilen vor nativer Neuberechnung und vor Änderung der Bedarfsidentität. 7 isolierte Adaptertests bestanden; zwei bestehende native Regressionen erweitert; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung und keine native Mehrfachaggregation. [Nachweis](docs/NATIVE_PROJECT_DRAFT_RELOCATION_19.0.5.178.102.md).


### 14.12.2026 – 19.0.5.178.103: Materialmatrix – eindeutige EK-Abweichungen

Ausgang `b0fc86d28c576cd38c2f14d8b1623264b882201f`: beide GitHub-Workflows success; 365 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsprüfungen erfolgreich. Separate Aggregationsprobe weiterhin 7 statt 3. Prozentabweichungen in allen drei Matrix-Tabellen erhalten die Vorzeichenfarbe; Excel-Regeln färben nur numerische Werte. Unbekannte Referenzen und Nullprozente bleiben neutral. Zwei lokale isolierte Testmethoden erfolgreich; native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine operative Projektaggregation. [Nachweis](docs/MATERIAL_MATRIX_NUMERIC_DELTA_19.0.5.178.103.md).


### 14.12.2026 – 19.0.5.178.104: Transaktionsschutz nativer Bedarfsidentitäten

Ausgang `b1f113ede84baa676a2ac09baac1d01e089f5604`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsprobe weiterhin 7 statt 3. Native Positionsanlage sperrt die gemeinsame Bedarfsidentität vor der Duplikatprüfung auch bei unterschiedlichen RFQ-Köpfen; konfliktbehaftete oder fehlende Bedarfe werden abgewiesen. Acht neue und 14 bestehende isolierte Regressionen bestanden; native Kandidaten-CI, echte Paralleltransaktionen und Enterprise/GUI offen. Keine historische oder produktive Änderung, keine native Mehrfachaggregation. [Nachweis](docs/NATIVE_REQUIREMENT_ROW_LOCK_19.0.5.178.104.md).


### 15.12.2026 – 19.0.5.178.105: Projektidentität im Beschaffungs-Dashboard

Ausgang `5e8ce535fdb89887074485d458adc75ba03e2e08`: Schnelltests 49412810532 und reguläre Community-Integration 49412810531 success; 1180 Python-Prüfungen einschließlich 6 übersprungener Fälle, 366 native Odoo-Tests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Die bestehende operative Beschaffungsliste zeigt Projekt-Nr. und tatsächlichen Projektnamen getrennt, der direkte Projektlink bleibt optional verfügbar; MA-Nr., Schrankanzahl, Kommissionierungszuständigkeit, Status, Mengenfortschritt und Aktionen bleiben erhalten. Lokal: Syntax der neuen Feld-/Methodenausschnitte, XML-Erweiterung, vier synthetische Chromium-Layouts mit und ohne Projektlink bei 1600/900 px sowie vier isolierte Zugriffsfälle am neuen Methodenkörper erfolgreich. Private Projekte bleiben ohne Berechtigungsaufweitung geschützt; native View-/Feld-/Rollenregression erweitert, Kandidaten-CI und Enterprise-/GUI-Abnahme offen. Keine historische oder produktive Änderung und keine native Mehrfachaggregation. [Nachweis](docs/PROCUREMENT_DASHBOARD_PROJECT_IDENTITY_19.0.5.178.105.md).


### 15.12.2026 – 19.0.5.178.106: Technische Mengenänderung mit Kostenvorschau

Ausgang `958356f4ec7f4b4db8033bd82919c9d6fbf54dfd`: Schnelltests 49422969404 und reguläre Community-Integration 49422969479 success (1175 isolierte Python-Prüfungen bestanden, 6 übersprungen; 366 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsprobe weiterhin 7 statt 3. Bestehende technische Matrixdialoge bieten jetzt zusätzlich eine ausdrückliche Mengenänderung je ausgewählter Zuordnung mit Kosten vorher/nachher und Abweichung je Verteiler sowie bestätigtem Änderungsgrund. Gleiche Artikel in anderen Verteilern, EK und ursprüngliche Angebotsbasis bleiben unangetastet. Zehn lokale isolierte Prüfungen der neuen Methodenausschnitte erfolgreich; native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung und keine native Mehrfachaggregation. [Nachweis](docs/MATERIAL_MATRIX_QUANTITY_PREVIEW_19.0.5.178.106.md).

### 15.12.2026 – 19.0.5.178.107: Exakte offene Liefermengen bis zur Buchungsmaske

Ausgang `b153cc1a336a1cec83c3e976d4bc9f253c1089b5`: Schnelltests 49434499185 und reguläre Community-Integration 49434499209 success (1178 isolierte Python-Prüfungen bestanden, 6 übersprungen; 76 JS-Prüfungen; 367 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsprobe weiterhin 7 statt 3. Wareneingangsübersicht, Bestellfilter und Buchungseinstiege benutzen exakte Lagereinheiten und die bestehende Bewegungsprüfung des Erfassungsdialogs. Native Mengen werden je Einzelbewegung gerundet abgeglichen; dadurch bleiben auch mehrere Kleinstlieferungen korrekt sichtbar. Bei einem 250er-Pack sind 249 erhaltene Stück nicht vollständig; ein offenes Stück bleibt buchbar. Unklare Historien blockieren neue Buchungseinstiege, exakte Wiederherstellung eines fehlenden, in der nativen Bestelleinheit nicht darstellbaren Teilpacks bleibt bewusst gesperrt. Elf lokale isolierte Prüfungen an rekonstruierten Methodenausschnitten bestanden; native Regression erweitert und neue native Regression ergänzt, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Buchungsänderung, keine native Mehrfachaggregation. [Nachweis](docs/RECEIPT_OVERVIEW_EXACT_19.0.5.178.107.md).


### 15.12.2026 – 19.0.5.178.108: Fehlende Restwareneingänge in exakter Lagereinheit

Ausgang `ccd35720e75a14422fe08f594f71adb738ad3982`: Schnelltests 49443436079 und Community 49443436149 success (1189 Python-Prüfungen bestanden, 6 übersprungen; 76 JS-Prüfungen; 368 native Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS); separate Aggregationsprobe 7 statt 3. Bestehende gesperrte Recovery erhält einen exakten, nativen Erzeugungspfad ohne bereits offene Eingänge, bei vollständig abgeglichener direkter Historie. Kein Buchen bei Erzeugung, keine historische oder produktive Datenänderung, keine Rechteerweiterung. Neun lokale isolierte Prüfungen von drei rekonstruierten Methoden bestanden, native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine vollständige Aggregation oder Gesamtfreigabe. [Nachweis](docs/RECEIPT_EXACT_RECOVERY_19.0.5.178.108.md).

### 15.12.2026 – 19.0.5.178.108: Regressionstest-Nachbesserung (keine Modulcodeänderung)

Ausgang `44ad0ac9d6fb640b301dac4d1f6f0612345ff7b7`: Schnelltests [49451059327](https://github.com/spreyer-prog/sab-p/actions/runs/49451059327) fehlgeschlagen (1199 Tests, 2 Errors, 6 übersprungen; veraltete Testdoppel akzeptieren den neuen Keyword-Parameter `exact_stock_quantity` nicht). Community [49451059341](https://github.com/spreyer-prog/sab-p/actions/runs/49451059341) success: 368 echte Odoo-Tests, 5 PostgreSQL-Prüfungen und 2 Mindestbestandsproben erfolgreich; separate native Aggregation unverändert KNOWN_FAIL_7_INSTEAD_OF_3. Beide Fehler lokal anhand des originalen Testskripts und des aus dem festen SHA rekonstruierten Methodenkörpers reproduziert (9 Tests, 2 Errors). Testdoppel korrigiert, sechs weitere Fälle für exakten Historienpfad, unvollständige Evidenz und Fehlerweitergabe; lokal 15/15 bestanden, Syntaxprüfung bestanden. Kein Eingriff in operative Methoden, Rechte, Buchungen oder Modulversion. Vollständige Kandidaten-CI separat zu prüfen. GitHub-Connector nutzbar; kein vollständiger lokaler Checkout (DNS für github.com fehlgeschlagen), kein lokales Odoo, Chromium-Navigation ohne authentifizierte Sitzung nach Zeitlimit abgebrochen, DNS für www.odoo.sh fehlgeschlagen; keine aktuelle Build-ID/Enterprise-Logs/GUI-Abnahme. Kein Merge oder Produktivzugriff. Nächster fachlicher Schwerpunkt bleibt native Mehrfachaggregation mit durchgängiger mengenbezogener Projekt-/Lagerallokation; keine vollständige Abnahme.


### 15.12.2026 – 19.0.5.178.109: Keine automatische Wiederverarbeitung historischer Lagerbewegungen

Ausgang `0855193f75c1239362aa4642fde1f5191c89fb8d`: Schnelltests 49458248070 success (1199 bestanden, 6 übersprungen, JS success); letzter Modulcode 44ad0ac9 mit Community 49451059341 success (368 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS; Aggregation weiterhin 7 statt 3). Drei operative Lager-/Retouren-Finalizer begrenzen automatische Spiegelung und Bedarfsstatus auf neu abgeschlossene Bewegungsidentitäten. Acht isolierte Prüfungen bestanden (Ausgang vier Failures); native Teil-/Rest-/Retourenregression ergänzt, Kandidaten-CI/Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine operative Mehrfachaggregation. [Nachweis](docs/STOCK_BOOKING_BOUNDARY_19.0.5.178.109.md).


### 15.12.2026 – 19.0.5.178.109: Isolierte Testharness-Korrektur

Ausgang `d58ba1d59c88abf5f526ff0e0671e186148183ed`: Schnelltests [49465698158](https://github.com/spreyer-prog/sab-p/actions/runs/49465698158) failure (1213 Python-Tests, 1 Failure, 1 Error, 6 übersprungen; Syntax/JS success). Die tatsächlichen Logs belegen einen nicht geladenen Snapshot-Helfer im Retouren-Testdoppel sowie eine veraltete AST-Annahme zur ersten Anweisung der Buchungsaktion. [Community 49465698154](https://github.com/spreyer-prog/sab-p/actions/runs/49465698154) success: 369 native Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Lokal beide Fehler in zwei rekonstruierten Testdateien (Original-Blob-SHAs identisch) und relevanten Modellquellen reproduziert (24 Tests, 1 Failure, 1 Error); korrigiert, zusätzlich zwei Retourenfälle (wiederholte Buchungsaktion, historische inkonsistente Zuordnung ohne Wiederverarbeitung); 26/26 bestanden, Syntaxprüfung bestanden. Der Guard-Vertrag erlaubt ausschließlich den konkret geprüften lesenden Snapshot vor der positiven Mengenprüfung, keine beliebige Voraktion. Kein Eingriff in operative Methoden, Modulversion, Rechte oder Buchungen. Kandidaten-CI separat zu prüfen. Odoo.sh-DNS und direkter Git-Zugang fehlgeschlagen, Chromium-Navigation ohne authentifizierte Sitzung nach Zeitlimit abgebrochen, keine lokale Odoo-Laufzeit. Offener PR #1 unangetastet, keine Produktivdaten/kein Merge/Force-Push. Vollständige Abnahme und native Mehrfachaggregation bleiben offen.


### 15.12.2026 – 19.0.5.178.110: Abgeglichene Bestellmengen in Projekt, Materialbedarf und Matrix

Ausgang `36cf78df203e3313e546c23cdb32b0820cd6e4cf`. Schnelltests [49473835199](https://github.com/spreyer-prog/sab-p/actions/runs/49473835199) success (1215 ausgeführt, 6 übersprungen; JS success); letzter operativer Modulstand [Community 49465698154](https://github.com/spreyer-prog/sab-p/actions/runs/49465698154) success (369 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben; separate Aggregation weiterhin KNOWN_FAIL_7_INSTEAD_OF_3). Die bestehende operative Wareneingangsprüfung wird nun auch für die lesenden Projekt-/Bedarfsanzeigen verwendet. Die Matrix erhält bei unplausibler Mengenhistorie den Hinweis „Mengenprüfung erforderlich“, bei weiterhin eindeutiger Bestellidentität bleiben Bestellnummer und Liefertermin sichtbar. Kein Sudo, keine neue ACL, keine Buchungs-/Retourenänderung und keine Historienkorrektur. Lokale isolierte Prüfung: 17/17 Mengen-/Anzeigeprüfungen und 9/9 Matrixprüfungen erfolgreich (Ausgangsnachstellung 9 Failures, 1 Error bei 17 und 1 Failure bei 9). Native synthetische Regression ergänzt; neue CI, Odoo.sh/GUI noch nicht nachgewiesen. [Nachweis](docs/REQUIREMENT_RECEIPT_RECONCILIATION_19.0.5.178.110.md). Vollständige Abnahme, Projektaggregation und revisionsübergreifende Abrechnung bleiben offen.


#### 15.12.2026 – CI-Nachprüfung .110 (nur Tests)

Schnelltests [49485059494](https://github.com/spreyer-prog/sab-p/actions/runs/49485059494), Ausgang `ab5b80c73488a8f60a80d65cd36f88eb503895de`: JavaScript success, Python 1234 Tests, 19 Errors, 6 übersprungen. Tatsächlicher Fehler in zwei älteren AST-Testadaptern: fehlender neuer Helfer im Test-Namespace. Beide lokal mit 2 bzw. 17 Errors reproduziert, die Testumgebung auf den neuen lesenden Pfad umgestellt und die fachlich nun ausdrücklich ungültige negative Netto-Menge als Prüfhinweis statt als scheinbar offenen gültigen Bedarf getestet. Lokaler Nachweis 11/11 und 15/15, neue Mengenprüfung 17/17 sowie Matrix 9/9 (zusammen 52/52) erfolgreich; Python-Syntaxprüfung der Testdateien erfolgreich, exakte Git-Blobs der beiden Korrekturen geprüft. Keine Modulcodeänderung oder Versionsanhebung. Native Integration [49485059450](https://github.com/spreyer-prog/sab-p/actions/runs/49485059450) beim Korrekturzeitpunkt noch laufend; Protokollabruf vor Abschluss 404. Neuer Schnelltest noch zu verifizieren; keine Odoo.sh-/GUI-Abnahme.


#### 15.12.2026 – native Fixture-Nachprüfung .110

Schnelltests des Testkorrektur-SHA `d0c8cf5436a716d89b157474d96929fddd796c0d`: [49485414674](https://github.com/spreyer-prog/sab-p/actions/runs/49485414674) abgeschlossen/success; tatsächlicher Python-Log 1234 Tests, davon 6 übersprungen (1228 erfolgreich), JS-Job success. Community-Modulcode-SHA ab5b80c73488a8f60a80d65cd36f88eb503895de: [49485059450](https://github.com/spreyer-prog/sab-p/actions/runs/49485059450) fehlgeschlagen: 1 Failure, 0 Errors bei 370 nativen Tests. Log 07:11:04 UTC: die neu ergänzte synthetische Probe hat die gespeicherte Mengenprüfanzeige nach direkter SQL-Manipulation ohne ORM-Abhängigkeitsneuberechnung geprüft; diese war noch False. Keine Bestätigung der nachfolgenden Assertions dieser Methode. Nur die synthetische Testfixture korrigiert: gespeicherte Anzeige nach künstlicher Änderung und Rücksetzung explizit neu berechnen, Rohwert weiter prüfen, alle Projekt-/Bedarfs-/Matrix-/Rollen-Assertions erhalten. Methodenausschnitt lokal syntaxgeprüft, keine native lokale Reproduktion. Operativer Modulcode/Modulversion unverändert. Native CI für die korrigierte Testfixture erneut erforderlich, kein Erfolg vorweggenommen.


### 15.12.2026 – 19.0.5.178.111: einheitliches Mengenraster im direkten Wareneingang

Ausgang `d99efab11c6e5fbb3fec818c14b463f7bde03959`: Schnelltests 49485932645 und Community 49485932549 success (1228/1234 Python, 6 übersprungen; 370 native Tests; 5 PostgreSQL-Prüfungen; 2 Mindestbestandsproben). Separate native Bestellaggregation weiterhin 7 statt 3. Gemeinsames begrenztes Mengenraster für Buchungsart, Übermengenanzeige, Mengenprüfung und Verteilung direkter Bewegungen; echte Übermengen/ungültige Einheiten weiter gesperrt. 13 lokale Kandidatenprüfungen erfolgreich (Ausgang: 6 Failures, 2 Errors). Native Meterrollen-Teil-/Restregression ergänzt, Kandidaten-CI und Odoo.sh/GUI offen. [Paketnachweis](docs/RECEIPT_ENTRY_GRID_19.0.5.178.111.md).


### 15.12.2026 – 19.0.5.178.112: operative Auslieferungsfreigabe (Teilpaket Punkt 5)

Projektliste/-detail öffnet die Verteiler-Fertigungsaufträge mit geprüftem Freigabestatus. Projektleitung erteilt die ausdrückliche Auslieferungsfreigabe mit Benutzer/Zeitpunkt unter Rollen- und Zeilensperren; keine Buchung, kein Versand, kein Kundenlieferschein. 11 isolierte lokale Prüfungen erfolgreich, zwei native Regressionen ergänzt. Kandidaten-CI, Odoo.sh und GUI offen. Native Lieferidentität, Mengen, Teil-/Sammellieferungen und PDF bleiben offen; Bestellaggregation weiterhin 7 statt 3. [Paketnachweis](docs/CABINET_DISPATCH_RELEASE_19.0.5.178.112.md).

### 15.12.2026 – 19.0.5.178.113: Schrankidentität und Fertigungsabschlussgrenze

Ausgang `580e92fe9e7e6c34d378a08f88b240e56557cf6f`: beide GitHub-Workflows success (373 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS); separate Aggregation weiterhin 7 statt 3. Beauftragte Schrankmenge und Verteilername in vorhandener Auslieferungsfreigabe sichtbar; nicht ganzzahlige/ungültige Stückzahlen blockieren Freigabe. Geschlossene Fertigung gegen direkte Schrittanlage, Löschung und Umhängen geschützt, gemeinsamer Transaktionsschutz mit Abschluss; bestehende sudo-Migration nur für Zuordnungsmetadaten. Sechs lokale isolierte Prüfungen erfolgreich, native Freigaberegression erweitert; Kandidaten-CI, echte Paralleltransaktionen und Odoo.sh/GUI noch offen. Keine Lieferung gebucht, keine Historie verändert. [Nachweis](docs/CABINET_DISPATCH_SCOPE_19.0.5.178.113.md).


### 15.12.2026 – 19.0.5.178.114: unveränderlicher Umfang der Auslieferungsfreigabe

Ausgang `c8a6580ae9337c1caa26e53ae04b5339cd218fc7`: Schnelltests [49501043699](https://github.com/spreyer-prog/sab-p/actions/runs/49501043699) und Community [49501043758](https://github.com/spreyer-prog/sab-p/actions/runs/49501043758) erfolgreich; 1258/1264 Python-Prüfungen (6 übersprungen), 373 native Odoo-Tests, fünf PostgreSQL-Prüfungen und zwei Mindestbestandsproben. Separate native Aggregationsdiagnose weiterhin 7 statt 3. Neue Auslieferungsfreigaben halten die exakte Auftrags-/Projekt-/Schrank-/Produktidentität und ganzzahlige Schrankmenge gemeinsam mit dem bisherigen Freigabedatum und Benutzer fest. Freigegebener Verteiler und Menge werden im Formular angezeigt, Menge auch in der Liste. Fehlende oder abweichende Freigabeumfänge erhalten einen Prüfstatus statt einer stillschweigenden aktuellen Freigabe. Frühere Genehmigungen werden nicht automatisch nachgetragen oder überschrieben. Lokal fünf isolierte Testmethoden bestanden, drei Verhaltensfälle auf dem rekonstruierten Ausgangspfad reproduziert; echte native Regression erweitert, Kandidaten-CI und GUI/Odoo.sh noch offen. Keine Lieferung gebucht, keine Änderung historischer Belege. Einzelne fertiggestellte Exemplare, native Lieferidentität, Teil-/Sammellieferungen und PDF bleiben offen. [Nachweis](docs/CABINET_DISPATCH_SNAPSHOT_19.0.5.178.114.md).

### 15.12.2026 – Kunden-Lieferentwürfe 19.0.5.178.115

Native Lieferentwürfe aus der Projektmaske für freigegebene Verteiler, Teil-/Sammelentwürfe, Storno und expliziter Fertigproduktbezug. Tatsächliche Lagerbuchung bleibt gesperrt. Keine vollständige Abnahme; native Kandidaten-CI, PDF/GUI und tatsächliche Auslieferung/Retouren offen. [Umsetzung und Grenzen](docs/CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).

19.0.5.178.116: Native Storno-Aufrufsequenz des Lieferentwurfs abgesichert; fünf isolierte Regressionstests bestanden. Projekt-Nr. im Entwurfsreport ergänzt. Native Gesamtprüfung offen; siehe [Entwicklungsnachweis](docs/CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).

19.0.5.178.117: Nativen Fehler der neuen Lieferentwurfsregression aus Job 152474930919 behoben (Übersetzungsfunktion durch lokale Tupelzuweisung überschattet). Sechs isolierte Tests erfolgreich; korrigierter nativer Test muss erneut laufen. Keine vollständige Abnahme.

### 15.12.2026 – 19.0.5.178.118: Lieferentwurf direkt aus Projektliste und native Druckregression

Basis `d7206a5950853d399e6eca8d512c2225ce7fd909`: Schnelltests 49526323382 success (1269 bestanden, 6 übersprungen), Community 49526323369 failure (1 Error von 374, KeyError report_name beim nativen Layout-Konfigurator). Der Standard-Druckdialog bleibt erhalten; native Regression prüft beide Aktionspfade und QWeb-HTML. Kompakte Listenaktion und rollenabhängige Sichtbarkeit in Liste/Formular, zwei lokale fragmentbasierte Prüfungen bestanden. Kandidaten-CI, PDF/GUI und tatsächliche Auslieferung bleiben offen. [Nachweis](docs/CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).


### 15.12.2026 – 19.0.5.178.119: Liefersperre bei ungeklärter nativer Kundenhistorie

Basis `104d3d0e3b9352235681598d70e519f371d81eee`: Schnelltests [49533742562](https://github.com/spreyer-prog/sab-p/actions/runs/49533742562) success (1271 bestanden, 6 übersprungen), Community [49533742543](https://github.com/spreyer-prog/sab-p/actions/runs/49533742543) success (374 native Tests ohne Failures/Errors einschließlich Lieferentwurf, QWeb-HTML und Storno, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS). Separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Native, nicht stornierte Kundenbewegungen ohne Verteileridentität werden über Firmen-/Auftragsbezug (exakte Herkunft bzw. vorhandene native Verkaufsreferenzen) vor Entwurfserstellung geprüft. Übersicht zeigt Prüfhinweis, keine auswählbare Menge; serverseitiger erneuter Check auch bei altem Dialog. Keine automatische historische Zuordnung, kein Buchen oder Verändern bestehender Bewegungen. Zwei lokale isolierte Tests des neuen Helfers (optionale sale_stock-Felder, Domainumfang, kein Auftrag) erfolgreich; echte native Regression mit fremdem bzw. passendem Ursprung und Storno ergänzt. Kandidaten-CI noch offen. Das Fehlen solcher Treffer beweist keine vollständige historische Liefermenge; nicht referenzierte Altlieferungen und zeitgleiche native Fremdprozesse bleiben gesondert zu prüfen. Auslieferungsbuchung weiterhin gesperrt. Kein lokaler vollständiger Checkout/Odoo; GitHub-API verfügbar, DNS github.com/www.odoo.sh fehlgeschlagen, Chromium nach 12 Sekunden ohne DOM beendet; keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs. GUI/PDF/Bestands-/Retourenabnahme offen. Keine Produktivdaten, kein Merge. [Details](docs/CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).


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


### 15.12.2026 – 19.0.5.178.131: Materialidentität vor nativer Bestellfreigabe und Versand
Ausgang `87d2d74a43f8db52b19d75a57ce08bf72aed4a87`: [Schnelltests 49656809620](https://github.com/spreyer-prog/sab-p/actions/runs/49656809620) und [Community 49656809627](https://github.com/spreyer-prog/sab-p/actions/runs/49656809627) completed/success. Gelesene tatsächliche Logs: 1327 Python-Tests, 6 übersprungen; 378 reguläre native Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3 (KNOWN_FAIL nach geprüftem Wareneingang/Rückgabe/Recovery/Rechnung). Operative Korrektur im bestehenden Freigabe-/Versand-Preflight: Einseitige, zusätzliche oder mehrfach aktive Materialidentitäten werden vor verbindlicher Freigabe und offenem Versand abgewiesen, auch wenn der doppelte Vorwärtslink in einem anderen RFQ liegt. Kein automatischer Datenumbau, keine Rechteerweiterung, keine historische Buchungsänderung. Der aktuelle singuläre Vertrag bleibt ausdrücklich bestehen; eine echte Mehrfachallokation muss diesen Vertrag gemeinsam mit der Bewegungs-/Mengenlogik ersetzen. Neun lokale isolierte Invariantenprüfungen erfolgreich; der bisherige Preflight akzeptierte im isolierten ORM-Doppel den fehlenden Rücklink, der Kandidat nicht. Zwei native Regressionen ergänzt; Kandidaten-CI und GUI offen. GitHub-API verfügbar, direkter Git- und Odoo.sh-DNS fehlgeschlagen, isolierter Chromium-Start ohne erfolgreiche Navigation, keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Logs. Keine vollständige Abnahme.


### 16.12.2026 – 19.0.5.178.132: mehrfach enthaltenes identisches NTG-Material
Ausgang `cd4334ee952e05299e0d1cb5d8be77ef682a104c`: [Schnelltests 49667445682](https://github.com/spreyer-prog/sab-p/actions/runs/49667445682) und [Community 49667445722](https://github.com/spreyer-prog/sab-p/actions/runs/49667445722) completed/success. Gelesener nativer Job: 380 Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS, separate Aggregationsprobe weiterhin 7 statt 3. Operative Nachtragskalkulation akzeptiert mehrere proportionale Normalpositionen desselben exakten Artikels derselben Einheit; summierte Materialmenge je Kalkulationseinheit sichtbar, einzelne Snapshots und tatsächlicher Projekt-EK bleiben erhalten. Beispiel 6 Stück à 13 EUR, Kalkulationsartikel 1+2 Stück: 2 Kalkulationseinheiten, 78 EUR Material-EK. Andere Produkte, optionale/fixe Mengen und Hilfsmaterial benötigen gesonderte Klärung. Wiederholung desselben Artikeltreffers öffnet bestehende NTG-Zeile. Kundenbeauftragung dokumentierbar, keine automatische Abrechnung, kein Materialrückfluss oder zusätzliche Bestellung. Sieben isolierte lokale Mengenprüfungen erfolgreich; neue isolierte/native Regressionen ergänzt. Kandidaten-CI und GUI/PDF-/Enterprise-Abnahme offen. Kein direkter Git-/Odoo.sh-DNS, kein authentifizierter Browser/Build/Logs, kein lokales Odoo. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. [Paketnachweis](docs/PURCHASE_NTG_REPEATED_COMPONENTS_19.0.5.178.132.md). Projektbezogene Mehrfachaggregation und Revisionsabrechnung bleiben offen.


### 16.12.2026 – 19.0.5.178.133: Mengeneinheiten vor Nachtragsabrechnung
Ausgang `40ecc70be6cf6165fb56e2e608a3d1e28a62d3d1`: [Schnelltests 49677893158](https://github.com/spreyer-prog/sab-p/actions/runs/49677893158) und [Community 49677893087](https://github.com/spreyer-prog/sab-p/actions/runs/49677893087) completed/success; tatsächliche Logs: 1345 Python-Tests einschließlich 6 übersprungen, 381 reguläre native Tests, fünf PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Operativer Rechnungsbuchungs-Guard bei offenen technischen NTG prüft gemeinsame UoM-Referenz, positive endliche Faktoren/Rundung und endliche Vertrags- und kumulierte Rechnungsmengen; keine dimensionsfremde Rechnung/Retoure als Teil- oder Schlussrechnung interpretieren. Kompatible Verpackungen und echte Teilrechnungen bleiben zulässig, fremde ungebuchte Entwürfe bleiben unberücksichtigt. 12 lokale isolierte Prüfungen der rekonstruierten Methodenrümpfe erfolgreich; Ausgang 5 Failures, 3 Errors. Bestehende native Buchungsregression mit synthetischem, zurückgerolltem inkompatiblem Rechnungsentwurf erweitert; Kandidaten-CI noch offen. Keine historische oder produktive Buchungsänderung. GitHub-API verfügbar, direktes Git und Odoo.sh-DNS fehlgeschlagen, isolierter Chromium-Start nach Zeitlimit ohne Seiteninhalt, keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs, keine lokale Odoo-Laufzeit. Kein Merge, kein Force-Push. Projektbezogene Mehrfachaggregation und verbindliche revisionsübergreifende Abrechnung bleiben offen; keine vollständige Abnahme.

### 16.12.2026 – 19.0.5.178.134: firmenbezogene native Lieferantenpreiszeilen
Ausgang `3ef10e2038e80fae32cb5f88f8495af265dc8c58`: [Schnelltests 49687389796](https://github.com/spreyer-prog/sab-p/actions/runs/49687389796) und [Community 49687389833](https://github.com/spreyer-prog/sab-p/actions/runs/49687389833) completed/success. Gelesene Logs: 1354 isolierte Python-Prüfungen einschließlich 6 übersprungen; 381 native Odoo-Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS, separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Operative Lieferantenpreissynchronisierung schützt fremde und globale native Preislistenzeilen vor Umwidmung in die aktive Firma. Bestehende eindeutige Firmenzeile wiederverwenden, sonst neue Zeile; ohne gültigen Firmenlink mehrdeutige Treffer nicht willkürlich auswählen. Sechs lokale isolierte Prüfungen am rekonstruierten Methodenkörper erfolgreich, Ausgang vier Failures. Native Regression für Firmenwechsel und tatsächliche RFQ-Erzeugung ergänzt; Kandidaten-CI offen. Kein direktes Git/Odoo.sh-DNS, kein authentifizierter Browser/Build/Logs und keine lokale Odoo-Laufzeit. Keine Migration oder historische Buchungsänderung. Die alte SAB-Verknüpfung bleibt ein zuletzt verwendeter Link, keine neue Firmenpreisdatenbank oder Währungsumrechnung. Projektbezogene Mehrfachaggregation und Revisionsabrechnung bleiben offen. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_SUPPLIERINFO_COMPANY_SCOPE_19.0.5.178.134.md).


### 16.12.2026 – 19.0.5.178.135: Lieferantenauswahl nach Firmenwechsel
Ausgang `7b0390e0fa892ee482e9a2ba13fca2dfc34ab861`: Schnelltests [49696399469](https://github.com/spreyer-prog/sab-p/actions/runs/49696399469) success; Community [49696399358](https://github.com/spreyer-prog/sab-p/actions/runs/49696399358) failure, gelesener Job 153082623790: 0 failed, 1 error(s) of 382 tests; KeyError 'domain' im Firmenwechsel-RFQ-Test. Die gemeinsame Lieferantenauswahl berücksichtigt bei zuletzt fremdem nativen Preiszeiger genau eine lesbare eigene Preiszeile mit exaktem Produkt, Kontakt und Lieferantencode. Kein fremder Preiszugriff, keine Umwidmung; unzulässige Firmen und mehrdeutige Treffer bleiben gesperrt. Acht lokale isolierte Kandidatentests erfolgreich, Ausgang zwei Failures, native Regression ergänzt und unverändert aktiv; neue CI/Odoo.sh/GUI noch offen. Direkter Git- und Odoo.sh-DNS gescheitert, Chromium ohne DOM, keine authentifizierte Sitzung oder Enterprise-Logs. Keine historische oder produktive Datenänderung. Projektaggregation und revisionsübergreifende Abrechnung offen. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/SUPPLIER_SELECTION_COMPANY_SCOPE_19.0.5.178.135.md).


### 16.12.2026 – CI-Korrektur zu 19.0.5.178.135 (nur Testbestand)
Ausgang `de85877230f60f7a8c6be0dd7fe49534013c9c2d`: [Schnelltests 49705600928](https://github.com/spreyer-prog/sab-p/actions/runs/49705600928) failure (Python-Job 153113317281: 1368 Tests, 8 Fehler, 6 übersprungen; Syntax und JavaScript erfolgreich). Acht vorhandene isolierte Lieferantenauswahltests scheitern an veralteten Testdoubles (`dict` ohne `env.companies`); die beiden produktiven Methodenkörper werden nun gemeinsam mit passenden Firmen-, Produkt-, Partner- und Lieferantenpreis-Testobjekten ausgeführt. Alle bisherigen Assertions bleiben erhalten; zusätzliche Negativprüfung für archivierte/fremde Produkte und unzulässige Firma. Lokale Reproduktion am rekonstruierten unveränderten Methodenkörper: vorher 8 Fehler, nachher 9/9 Tests erfolgreich, Testdatei syntaktisch gültig. [Community 49705600935](https://github.com/spreyer-prog/sab-p/actions/runs/49705600935) success: Job 153113316999, 382 reguläre Odoo-Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Separater nativer Aggregationstest weiterhin ausdrücklich `KNOWN_FAIL_7_INSTEAD_OF_3`. Modulversion unverändert, keine produktiven Methoden geändert, keine Tests deaktiviert. Kein vollständiger lokaler Checkout (Git-DNS), isolierter SHA-basierter Kandidat. Odoo.sh-DNS fehlgeschlagen, Chromium nach 12 s ohne DOM, keine authentifizierte Sitzung/Build-ID/Logs; keine lokale Odoo-/PostgreSQL-Laufzeit. Neuer CI-Nachweis noch offen. Kein Merge/Force-Push/Produktivzugriff. Nächster operativer Schwerpunkt: Mehrfachallokation im nativen Bestell-/Lager-/Projektstatus-Verbund; keine Aktivierung ohne Mengen- und Retourenregression.


### 16.12.2026 – 19.0.5.178.136: unveränderliche Bedarfsherkunft
Ausgang `1912b4e67957891c4f4461ac0e61f22763c3d6f9`, Schnelltests [49713179803](https://github.com/spreyer-prog/sab-p/actions/runs/49713179803) success (1369 Tests, 6 übersprungen). Falscher Stücklistenkopf bei Bedarfserzeugung wird abgewiesen; direkte Umbindung der Herkunft gesperrt. Native Bestellerzeugung/-freigabe/-versand und Matrix prüfen die Zuordnung; keine automatische historische Korrektur. Acht lokale isolierte Methodenkörperprüfungen erfolgreich (Ausgang 5 Failures/1 Error), zwei native Regressionen ergänzt; Kandidaten-CI/Odoo.sh/GUI noch offen. Direkter Git-DNS und Odoo.sh-Zugang fehlgeschlagen (Chromium ERR_BLOCKED_BY_ADMINISTRATOR). Aggregation 7→3 und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](docs/REQUIREMENT_SOURCE_IDENTITY_19.0.5.178.136.md).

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

### 16.12.2026 – BMK in der operativen Materialmatrix (19.0.5.178.142)
Ausgang: `38b0fe1941574b38c0e3cd33ce03c240e4e7482c`. Manuelles Betriebsmittelkennzeichen an der technischen Einzelposition, Anzeige derselben Herkunft in Auftrags- und Einkaufsmatrix einschließlich XLSX. Bei mehreren oder teilweise fehlenden Kennzeichen ausdrücklich „Nicht eindeutig“, bei durchgehend fehlenden „–“. Keine automatische BMK-Erfindung, keine historische Datenkorrektur, keine Änderung an Mengen oder Preisen. Sieben isolierte lokale Prüffälle des neuen BMK-Helfers erfolgreich; native Regression und Exporttests ergänzt, Ausführung über CI ausstehend. Community des Ausgangs-SHA: 386 Tests ohne Fehler, 5 PostgreSQL-Prüfungen, Mindestbestandsproben PASS, native Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Odoo.sh-DNS/Browser ohne nutzbare Sitzung, keine Enterprise-Abnahme. Operative Mehrfachallokation und revisionsübergreifende Abrechnung bleiben offen.

CI-Nachtrag: Schnelltests 49802101764 (1.417 Tests, 6 übersprungen, 1 Fehler) zeigten eine bisherige feste Spaltenanzahl im Matrix-Regressionstest. Erwartung um das neue BMK erweitert; zusätzlich HTML-Escaping des Kennzeichens geprüft. Keine weitere operative Änderung.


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

### 17.12.2026 – echte Community-GUI-Abnahme der Materialmatrix
- Bestehenden Integrationsworkflow um Live-Browsertest der technischen Mengenänderung (UV3) mit persistenter Kosten-/Revisionskontrolle erweitert. Modulversion unverändert; Ergebnis des neuen CI-Laufs noch offen. [Nachweis und Grenzen](docs/LIVE_MATRIX_GUI_2026-12-17.md). Native Bestellaggregation und vollständige Abnahme bleiben offen.


### 17.12.2026 – 19.0.5.178.155: Preisvollständigkeit im Materialfreigabedialog und Live-GUI-Technikfreigabe
Ausgang `2b05791c5c09a5db06d18c0abba52f3a0d612a26`: Schnelltests 49970617709 und Community 49970617659 success (1479 Python, 393 native Odoo, 5 PostgreSQL, 2 Mindestbestandsproben PASS). Tatsächlich gelesener GUI-PASS für UV1=6/UV2=6/UV3=9, Angebots-EK 180, aktuell 210, Revision +1. Separate Aggregation weiterhin 7 statt 3 und 2 statt 1. Freigabedialog zeigt bei fehlenden verbindlichen Preisen keine irreführenden numerischen Einsparungen mehr; vorhandene Freigaberegeln unverändert. Acht lokale isolierte Prüfungen bestanden; native Regression und erweiterter echter Browserpfad für UV3-Kostenreview/Freigabe ergänzt, Kandidaten-CI und Enterprise/GUI offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_REVIEW_PRICE_VISIBILITY_19.0.5.178.155.md).

### 17.12.2026 – 19.0.5.178.156: Freigabedialog / Transient-Cache

Ausgang `8084b714d21cfcd74f1afba2e21d9e4f6b2968f2`: Schnelltests [49979313606](https://github.com/spreyer-prog/sab-p/actions/runs/49979313606) success, 1487 Python; Community [49979313563](https://github.com/spreyer-prog/sab-p/actions/runs/49979313563) rot (1 failed, 0 errors of 394), tatsächlicher Fehler `current_price_complete` bleibt nach Preisänderung im gleichen Transient-Cache True. Odoo-19-Quellcode bestätigt absichtliche Abhängigkeitsgrenze. Operativer Browser-Lesepfad aktualisiert zusammengehörige Anzeigefelder, veralteter Prüfstand warnt und sperrt Freigabe; serverseitig unveränderter Fingerprint und aktuelle Preisbasis statt transientem Cache. Acht isolierte lokale Kandidatenprüfungen erfolgreich (Ausgang zwei Failures/drei Errors); native Regression und View-Test ergänzt, Kandidaten-CI und echte GUI-Freigabe offen. Keine historische/produktive Änderung. Aggregation und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_REVIEW_REFRESH_19.0.5.178.156.md).


### 17.12.2026 – 19.0.5.178.157
Direkte technische Kostenprüfung/Freigabe je Verteiler in der Materialmatrix, bestehender Freigabeprozess wiederverwendet. Native/GUI-Abnahme des neuen Commits offen. [Paketnachweis](docs/MATERIAL_MATRIX_DIRECT_REVIEW_19.0.5.178.157.md).


### 17.12.2026 – 19.0.5.178.158: direkte Materialmatrix-Dialoge
Ausgang `2286c24dabe7db4dc488d86e817905df2c473d21`: Schnelltests 49996603383 success (1496 Python), Community 49996603156 rot; 396 reguläre native Tests erfolgreich und Live-Mengenprüfung PASS, sichtbarer UV3-Kostenvergleich nach Linkklick nicht erreicht. Odoo 19 Action-Service benötigt bei direktem ORM-Aufruf explizite views; fehlendes Attribut auch in Einkaufs- und Lieferantendialogen korrigiert, Rollen und Buchungsregeln unverändert. Vier lokale isolierte Methodenprüfungen bestanden; native Regression erweitert, Kandidaten-CI und GUI/Odoo.sh noch offen. Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_DIALOG_ACTION_19.0.5.178.158.md).


### 17.12.2026 – 19.0.5.178.159
Direkter Übergabedialog je freigegebenem Verteiler aus der Materialmatrix; native Regression und reale Einkaufs-GUI-Prüfung ergänzt. Ausgang .158: Community-GUI-Technikfreigabe nachgewiesen; Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Neue native/GUI-Abnahme und Enterprise offen. Details: [Materialmatrix-Übergabe]( docs/MATERIAL_MATRIX_HANDOVER_19.0.5.178.159.md).

### 17.12.2026 – 19.0.5.178.160: reine Einkaufsrolle in der Materialmatrix
Ausgang `45b6e85b57b0a61dd93e7235e6cc34c9c5767e77`: Schnelltests [50015651876](https://github.com/spreyer-prog/sab-p/actions/runs/50015651876) success; Community [50015651641](https://github.com/spreyer-prog/sab-p/actions/runs/50015651641) rot trotz 396 regulärer nativer Tests ohne Fehler, beider Mindestbestandsproben PASS und erfolgreicher Live-Technikfreigabe sowie UV3-Übergabe. Aus tatsächlichem Serverlog und Screenshot: der reine Einkäufer konnte die Paketmaske wegen Zugriff auf `sab.project.bom.production_order_ids` nicht laden. Der abgeleitete Fertigungszähler erhält denselben ORM-Leseumfang wie Fertigungsaufträge; Listen-/Formansicht und Produktionsaktion entsprechend eingeschränkt, keine ACL-Erweiterung oder sudo. Native Rollenregression ergänzt, unveränderte Live-Einkaufsprüfung bleibt verpflichtend. Vier lokale isolierte AST/XML-Prüfungen an Kandidatenfragmenten erfolgreich; neue CI/GUI und Odoo.sh nicht vorab nachgewiesen. Aggregationsproben weiterhin 7 statt 3 und 2 statt 1; revisionsübergreifende Abrechnung offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_BUYER_PRODUCTION_SCOPE_19.0.5.178.160.md).

### 17.12.2026 – 19.0.5.178.161: operative Einkaufs-Materialmatrix sichtbar
Ausgang `7c27239e4521230df06dae19535c77db865e8fac`: Schnelltests [50025787435](https://github.com/spreyer-prog/sab-p/actions/runs/50025787435) success (1501 Python-Testfälle), Community [50025787353](https://github.com/spreyer-prog/sab-p/actions/runs/50025787353) rot trotz 397 regulärer nativer Tests ohne Failures/Errors, 5 PostgreSQL-Tests, 2 Mindestbestandsproben PASS und erfolgreicher Live-Technikfreigabe/Übergabe. Käuferformular öffnet, aber vorhandene View blendet Matrix gerade für cabinet-first aus. Bestehendes Matrix-Widget einmalig im Beschaffungspaket vor die Stammdaten verschoben und sichtbar gemacht, keine Berechtigungs- oder Buchungsänderung. Vier isolierte XML-Fragmentprüfungen erfolgreich; Quellcode-/native View-Regression und echte Browserprüfung ergänzt. Kandidaten-CI/Einkaufs-GUI/Enterprise offen; native Aggregation weiterhin 7 statt 3 / 2 statt 1, revisionsübergreifende Abrechnung offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATERIAL_MATRIX_PURCHASING_VISIBILITY_19.0.5.178.161.md).


### 18.12.2026 – 19.0.5.178.186: Direkter Artikelaustausch in der Verteilermatrix
Ausgang `eab82a3eb564a44c5590f3b3a3e06116d0fe69b5`: beide Workflows erfolgreich, 1647 isolierte Python-, 415 native Odoo-Tests, 8 PostgreSQL-, 4 reale ORM-Sitzungsszenarien und 2 Mindestbestandsproben bestanden. Operativer Link „Tauschen“ je bearbeitbarem Verteiler nutzt den bestehenden auditierten Dialog; native und echte Community-GUI-Regression erweitert. Kandidaten-CI/Odoo.sh noch offen. Aggregation 7 statt 3 / 2 statt 1 bleibt offen; keine vollständige Abnahme. [Nachweis](docs/MATERIAL_MATRIX_DIRECT_CABINET_REPLACEMENT_19.0.5.178.186.md).


### 19.12.2026 – 19.0.5.178.194: Vertragsobergrenze nach Nachtragsklärung
Ausgang `0e7721210cbabc778f6722e08488519fed556bda`: Schnelltests und reguläre Community-Integration erfolgreich, beide separaten Aggregationsproben weiterhin KNOWN_FAIL. Native Rechnungspostingprüfung für Mengen und Nettobeträge bei technischen Einkaufsnachtragsrevisionen bleibt auch nach Klärung aktiv, gültige Schlussrechnung bleibt möglich. Neun isolierte Kandidatenprüfungen erfolgreich (drei Fehler am bisherigen Aufruf); native Regression erweitert, neue CI und Enterprise offen. Keine revisionsübergreifende Abrechnungsfreigabe, keine Bestellaggregation, keine historischen Datenänderungen. [Nachweis](docs/PURCHASE_NTG_RESOLVED_BILLING_CEILING_19.0.5.178.194.md).


### 19.12.2026 – 19.0.5.178.213: tatsächlicher Produktionslagerort im Kommissionierungsabgleich
Ausgang `e598537883c59e2d769811bf923fda5488febea9`: Schnelltests 50538297549 success (1814 Python, 21 JS), Community 50538297550 failure (0 failed, 2 errors of 430; fehlende XML-ID stock.stock_location_production in beiden neuen Kommissionierungsregressionen). Lesender Abgleich verwendet tatsächlichen abgeschlossenen Picking-Zielort mit Firmen-, Nutzungs-, Lese- und Move-Identitätsprüfung statt Legacy-XML-ID. 8 lokale isolierte Prüfungen bestanden (Ausgang: 3 Errors); beide nativen Regressionen bleiben aktiv und um Zielortassertionen erweitert. Kandidaten-CI/Enterprise offen; keine historische/produktive Änderung, native Aggregation und revisionsübergreifende Abrechnung nicht gelöst. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MINIMUM_STOCK_COMMISSION_DESTINATION_19.0.5.178.213.md).

### 20.12.2026 – 19.0.5.178.216: erste Nichtabrechnung nur für gespeicherten Prüfstand
Kaufmännische Erstentscheidung sperrt geänderten Materialstand zwischen Begründung und Entscheidung; erneutes Speichern nach Prüfung erforderlich, historische Entscheidungen unverändert. 6 lokale isolierte Prüfungen bestanden, native Kandidatenabnahme/Enterprise offen. Beide native Aggregationsdiagnosen am Ausgang weiterhin KNOWN_FAIL. [Paketnachweis](docs/PURCHASE_NTG_INITIAL_NO_BILL_SCOPE_19.0.5.178.216.md).


### 20.12.2026 – 19.0.5.178.217: Kundenbeauftragungsnachweis für den geprüften Nachtragsumfang
Ausgang `01de88c09977d8adf4e28a8c4de83d19195719b6`: Schnelltests 50561712081 und Community 50561712061 success; 1837 Python-Tests ausgeführt, 21 JS, 430 native Odoo-Tests ohne Fehler, 8 PostgreSQL-Tests, beide Mindestbestandsproben PASS. Beide Aggregationsdiagnosen KNOWN_FAIL. Operative Nachweiserfassung und dokumentierte Kundenbeauftragung nutzen denselben exakten Material-/NTG-Kalkulationssnapshot; alte oder veränderte Nachweise sperren die Entscheidung bis erneuter Prüfung und Speicherung. Acht isolierte lokale Kandidatenprüfungen erfolgreich, bestehende native Regression erweitert. Kandidaten-CI, Enterprise und GUI offen. Keine historische oder produktive Änderung, keine native Aggregation, keine verbindliche revisionsübergreifende Fakturierung. [Nachweis](docs/PURCHASE_NTG_CUSTOMER_EVIDENCE_SCOPE_19.0.5.178.217.md).


### 19.0.5.178.218 – Eindeutiger Fertigproduktbestand bei nativer Reservierung

Basis `46ea66dfb9ff7aeb685982f8d09d7c502ac1aec5`: Schnelltests [50567960217](https://github.com/spreyer-prog/sab-p/actions/runs/50567960217) und Community [50567960260](https://github.com/spreyer-prog/sab-p/actions/runs/50567960260) success; 1845 Python, 21 JS, 430 reguläre native Odoo-Tests, 8 PostgreSQL-Prüfungen, zwei Mindestbestandsproben PASS. Aggregation weiterhin 7 statt 3 und 2 statt 1. Anzeige und tatsächliche nichtstrikte native Reservierung verwenden die identische Eignungsdomain für lose firmeneigene Fertigprodukte. Scope auf geschützte direkte Move-Reservierung begrenzt; strikte Quant-Operationen, normale Lagerbewegungen und Rücknahmen bleiben unverändert. Sechs isolierte Fragmenttests bestanden, bestehende native Liefer-/Retourenregression erweitert, neue native CI und Enterprise/GUI offen. Odoo.sh-Navigation blockiert; kein vollständiger lokaler Checkout oder Odoo-Laufzeit. Keine historischen oder produktiven Datenänderungen. [Nachweis](docs/CABINET_ELIGIBLE_NATIVE_RESERVATION_19.0.5.178.218.md)


### 20.12.2026 – Schnelltestreparatur Fertigproduktbestand (Modul 19.0.5.178.218)
Ausgang `6ec1bf03b3c3a4eef55b8209b213829d20df2061`: Schnelltests 50572449016 failure, 1851 Python-Tests, 1 NameError im AST-Test; JS success. Community 50572449017 success, 430 reguläre Odoo-Tests, 8 PostgreSQL, 2 Mindestbestandsproben PASS, native Aggregation weiterhin 7 statt 3 und 2 statt 1. Test lädt tatsächlichen Eignungshelfer und prüft zusätzliche Domainkriterien; lokal Ausgang 1 Error, Kandidat 5/5 PASS. Kein produktiver Modellcode geändert; Modulversion bleibt .218. Neue CI und Enterprise-Abnahme offen. [Nachweis](docs/CABINET_STOCK_READINESS_TEST_FIX_2026-12-20.md).


### 20.12.2026 – Persistenznachweis in nativen Aggregationsproben (Modul unverändert 19.0.5.178.218)
Ausgang `a8c9378781293a6ba036014a164fe791029183aa`: Schnelltests 50577257887 success (1851 Python, 21 JS); keine neue Community-CI für den Ausgang, letzter Community-Lauf 50572449017 am Vorgänger mit 430 nativen Tests ohne Fehler, 8 PostgreSQL-Tests und beiden Aggregationsdiagnosen KNOWN_FAIL. Die beiden nativen Lifecycle-Proben prüfen nun zusätzlich die tatsächlichen persistierten Allokationen pro Bedarf und ihre unveränderten Identitäten/Mengen über Bestätigung, Wareneingang, Retouren, Wiederöffnung und Rechnung (7→3). Unterschiedliche Preise bleiben in einer bestehenden regulären nativen Regression getrennt und persistiert. Sechs lokale isolierte Assertionstests bestanden; neue native CI und Odoo.sh-Abnahme offen. Keine operative Aggregation, keine historische oder produktive Änderung. [Nachweis](docs/NATIVE_AGGREGATION_ALLOCATION_ACCEPTANCE_2026-12-20.md).

### 20.12.2026 – 19.0.5.178.219: Verbindliche Originalaufteilung bei nachverfolgten Projektretouren
Ausgang `d4cecd58dcd9596e3f8a648ecddc790c4c4ad023`: Schnelltests 50583075085 und Community 50583075050 success; 1857 Python, 21 JS, 430 reguläre Odoo-Tests, 8 PostgreSQL, 2 Mindestbestandsproben. Aggregation weiterhin 7 statt 3 und 2 statt 1. Neue nachverfolgte Projektretouren benötigen beim Dialog, nativen Buchungseinstieg und Ledgerabgleich den nachgewiesenen ursprünglichen Projekt-/Freilageranteil; kein Legacy-Fallback. 13 isolierte lokale Methodenkörperprüfungen erfolgreich (Ausgang 5 Fehler), native Regression erweitert; neue CI, Odoo.sh und GUI offen. Keine historischen/produktiven Änderungen. [Nachweis](docs/TRACKED_RETURN_RECEIPT_EVIDENCE_19.0.5.178.219.md).


### 20.12.2026 – 19.0.5.178.220: Retouren-Ledger bei Wiederholung und Folgekorrektur
Ausgang `7279a1079d2acaa16b1c3646222eb8bb1c20e6aa`: Schnelltests 50588336230 und Community 50588336125 success; 1861 Python, 21 JS, 430 reguläre native Tests, 8 PostgreSQL, 2 Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben weiter 7 statt 3 und 2 statt 1. Operative Retourenbrücke verifiziert vorhandene Entnahme-/Freigabeereignisse vor Wiederholungsrückkehr und Folgekorrektur; für nachverfolgte neue Retouren kein Legacy-Fallback bei fehlendem Ursprungslink. 19 isolierte Tests mit tatsächlichen Kandidatenmethoden bestanden (11 fehlgeschlagene Sollprüfungen im Ausgang); native Regression erweitert, neue CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine native Aggregation. [Nachweis](docs/TRACKED_RETURN_LEDGER_REPLAY_19.0.5.178.220.md).


### 20.12.2026 – 19.0.5.178.221: Atomare Wareneingangs-/Retourenbuchungsgrenze
Ausgang `5cd5f8eed7f9217df694cbbbfc1dfb6366330dab`: Schnelltests 50594151843 und Community 50594151819 success; 1866 Python, 21 JS, 430 reguläre native Tests, 8 PostgreSQL, 2 Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben weiter 7 statt 3 und 2 statt 1. Eigene Savepoints für geschützte native Lieferantenbuchung (beide Einstiege) und Retourenwizard, auch bei vom Aufrufer abgefangenem Fehler; Rechnungssperre unverändert. Fünf isolierte Kandidatentests erfolgreich (Ausgang sechs fehlgeschlagene Assertions/Subtests); native Regression erweitert, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine native Aggregation. [Nachweis](docs/NATIVE_RECEIPT_BOOKING_ATOMICITY_19.0.5.178.221.md).


### 20.12.2026 – 19.0.5.178.222: Atomare Lieferantenstammdaten-Synchronisierung
Ausgang `cbb72b35b0b5197e7316c69f557f30974f073626`: Schnelltests 50599320801 und Community 50599320789 success; 1871 Python, JS erfolgreich, 430 reguläre native Tests, 8 PostgreSQL, 2 Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben weiter 7 statt 3 und 2 statt 1. Gemeinsame Savepoints bei Anlage/Änderung von SAB-Lieferanten und Lieferantenartikeln einschließlich nativer Partner-/Preislistensynchronisierung. Vier isolierte Kandidatentests erfolgreich (Ausgang vier fehlgeschlagene Subtests); native Regression erweitert, Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historischen/produktiven Änderungen oder native Aggregation. [Nachweis](docs/SUPPLIER_MASTER_SYNC_ATOMICITY_19.0.5.178.222.md).

### 20.12.2026 – 19.0.5.178.223: Atomare native Bestelllebenszyklus-Grenze
Ausgang `54f2deee5be37b566a7bbde7f8218ebb9d10ce44`: Schnelltests 50603960078 und Community 50603960120 success; 1875 Python, JS erfolgreich, 431 reguläre native Tests, 8 PostgreSQL, zwei Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben weiter 7 statt 3 und 2 statt 1. Gemeinsame Savepoints bei Bestätigung, Freigabe, Storno und nativer Löschung geschützter Bestellungen/Positionen. Fünf isolierte lokale Kandidatentests erfolgreich (Pass-through ohne neue Savepoints zehn fehlgeschlagene Assertions/Subtests), drei native Regressionen ergänzt; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine native Aggregation. [Nachweis](docs/NATIVE_PURCHASE_LIFECYCLE_ATOMICITY_19.0.5.178.223.md).


### 20.12.2026 – Native Bestelllebenszyklus-CI korrigiert (Modul 19.0.5.178.223 unverändert)
Ausgang `2cb9215508e0a4d8509ce1fa5cc7655b3e992a12`: Schnelltests 50610269341 success (1880 Python, JS success); Community 50610269376 failure, 2 fehlgeschlagene Subtests bei 434 regulären Tests. Native Bestätigung erreicht die bisher gepatchte Bedarfssynchronisierung nicht; Folgeprüfung mit falschem Ausgangsstatus. Regression auf tatsächlich ausgeführte Auditpfade umgestellt, drei Übergänge und Rückabwicklung inkl. Audit, Bestandsbewegungen und Allokation geprüft bzw. in der neuen nativen Regression vorgeschrieben. Lokale Methodensyntax erfolgreich, native Kandidaten-CI noch offen. Keine Änderung der operativen Geschäftslogik, keine native Aggregation, keine historische oder produktive Änderung. [Nachweis](docs/NATIVE_PURCHASE_LIFECYCLE_CI_FIX_2026-12-20.md).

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
Ausgang `b5e7b0c96f307ba96532e2a9070215a07e028770`: Schnelltests 50711156516 success, Community 50711156440 failure (1 failed, 0 errors of 442). Fehlerhafte XPath-Auswahl in getrennten Tabellencontainern lokal reproduziert. Native Regression korrigiert und um exakte HTML-Mengen, Kosten pro Verteiler und Gesamt sowie numerische XLSX-Zellen aller drei Blätter erweitert. 7 lokale Prüfungen des Assertion-Blocks mit synthetischem HTML/XLSX bestanden; keine lokale Odoo-Ausführung. Native Kandidaten-CI und Odoo.sh/GUI noch offen. Keine Änderung der Modulversion oder des Geschäftscodes, keine historische oder produktive Änderung. Aggregation weiterhin nicht abgenommen; Ausgangslauf brach vor der getrennten Diagnose ab. [Nachweis](docs/PROJECT_MULTI_ORDER_MATERIAL_MATRIX_CI_2026-12-21.md).


### 21.12.2026 – 19.0.5.178.238: vollständiger Matrixumfang auch bei genau einem Auftrag
Ausgang `775056b3bc5e4055be1c752682024cd24213c7c0`: Schnelltests [50724198207](https://github.com/spreyer-prog/sab-p/actions/runs/50724198207) und Community [50724198230](https://github.com/spreyer-prog/sab-p/actions/runs/50724198230) success; gelesene Logs 1974 Python-Tests, 442 reguläre native Tests ohne Fehler, 8 PostgreSQL-Tests, vier reale ORM-Parallelszenarien, beide Mindestbestandsproben und Matrix-GUI PASS. Separate Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Gemeinsame operative Vollständigkeitsprüfung bei bestätigter Auftragsmatrix, Export und projektweitem Ein-Auftrag-Einstieg. Unvollständige aktive Verteiler werden nicht als Gesamt-EK ausgegeben. 11 lokale isolierte Prüfungen der Kandidatenfragmente (4 Fehler beim bisherigen direkten Projekt-Routing), native synthetische Regression ergänzt; Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung, keine native Aggregation.
[Nachweis](docs/MATERIAL_MATRIX_COMPLETE_SCOPE_19.0.5.178.238.md).


### 21.12.2026 – 19.0.5.178.239: vollständige Herkunft gemischter Projektbestellentwürfe

Ausgang `21ff40445de6c3a88335ffe7b230601924b26514`: Schnelltests 50731263483 und Community 50731263498 success; gelesene Logs 1979 Python, 21 JS, 443 reguläre native Tests ohne Fehler, 8 PostgreSQL, zwei Mindestbestandsproben und Matrix-GUI PASS. Separate Aggregationsdiagnosen 7 statt 3 und 2 statt 1. Neue Bestellentwürfe verwenden je Projekt die Nummer oder den individuellen Namensersatz; bisher ging ein Altprojekt ohne Nummer in gemischten Gruppen aus origin verloren. Sechs isolierte Kandidatenprüfungen erfolgreich; neue native Regression ergänzt, Kandidaten-CI und Enterprise offen. Keine historische oder produktive Datenänderung, keine native Aggregation. Nachweis: [NATIVE_RFQ_PROJECT_ORIGIN_19.0.5.178.239.md](docs/NATIVE_RFQ_PROJECT_ORIGIN_19.0.5.178.239.md).


### 21.12.2026 – CI-Korrektur zu 19.0.5.178.239 (Testpaket)

Ausgang `d5cb0ae5f795952a35c04597d87b1aa11855761d`: Schnelltests [50738939796](https://github.com/spreyer-prog/sab-p/actions/runs/50738939796) failure (1985 Python-Tests, 6 Errors wegen fehlender Modellmethode im Testdouble; Syntax/JS erfolgreich); [Community 50738939791](https://github.com/spreyer-prog/sab-p/actions/runs/50738939791) success (444 reguläre native Tests, 8 PostgreSQL). Separate Aggregationsdiagnosen 7 statt 3 und 2 statt 1 weiterhin negativ. Testdouble bindet tatsächlichen Modellhelper, bisherige Assertions unverändert, zusätzliche gemischte Herkunftsregression. Lokal aus gelesenen Methodenausschnitten 6 Errors reproduziert, Kandidat 7/7 erfolgreich; Blob identisch. Keine Änderung der Geschäftslogik oder Modulversion, Kandidaten-CI und Enterprise/GUI offen, kein produktiver Zugriff. [Nachweis](docs/NATIVE_RFQ_PROJECT_ORIGIN_CI_2026-12-21.md).


### 21.12.2026 – 19.0.5.178.240: Abrechnung beauftragter Nullmengen

Ausgang `53103386879073a56014a45b189d6631f782bc22`: Schnelltests [50746443974](https://github.com/spreyer-prog/sab-p/actions/runs/50746443974) success (1986 Python, 21 JS laut Joblogs). Für diesen Test-only-Commit kein eigener Community-Lauf; vorherige Community [50738939791](https://github.com/spreyer-prog/sab-p/actions/runs/50738939791) zum SHA d5cb0ae5f795952a35c04597d87b1aa11855761d: 444 reguläre native Tests, 8 PostgreSQL, separate Aggregationsproben 7 statt 3 und 2 statt 1. Neue operative Buchungssperre für aktuelle normale Rechnungspositionen mit vertraglicher Nullmenge bei Bestellungen mit NTG-Prüfung, auch nach deren Erledigung. 10 isolierte lokale Methodenausschnitt-Prüfungen mit synthetischen Testobjekten bestanden (5 Fehler im Ausgang). Native bestehende Buchungsregression und Schnelltests erweitert; Kandidaten-CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung. Keine native Bestellaggregation und keine vollständige revisionsübergreifende Abrechnung. [Paketnachweis](docs/NATIVE_NTG_ZERO_CONTRACT_QUANTITY_19.0.5.178.240.md).

### 21.12.2026 – 19.0.5.178.241: exakte Mengenobergrenze bei NTG-Rechnungen und -Gutschriften

Ausgang `ac3ff9b8e42da4a0a45c749a21aa9a754ca5ef31`: Schnelltests 50755823860 und Community 50755823877 success; 1990 Python, 21 JS, 444 reguläre Odoo-Tests, 8 PostgreSQL, 4 ORM-Szenarien, beide Mindestbestandsproben und Community-Matrix-GUI bestanden. Separate Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Neue Buchungssperre für Mengenüberschreitungen unterhalb der UoM-Rundung; positive kleine Vertragspositionen werden nicht mehr übersprungen. 13 isolierte Methodenausschnitt-Prüfungen mit synthetischen Testdoppeln erfolgreich (Ausgang 8 Fehler). Sechs reguläre Schnelltestmethoden und bestehende native Buchungsregression erweitert, neue CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung. Keine native Bestellaggregation oder vollständige revisionsübergreifende Abrechnung. [Paketnachweis](docs/NATIVE_NTG_EXACT_QUANTITY_CEILING_19.0.5.178.241.md).


### 21.12.2026 – CI-Korrektur zu 19.0.5.178.241 (Testpaket)

Ausgang `7b6a6852391c7655d2757d3320466f1cb4292916`: Schnelltests 50764675785 failure (1996 Python, 7 Errors: fehlender Originalhelper im AST-Testkontext), JS success; Community 50764675674 success (444 native Tests, 8 PostgreSQL, 4 ORM-Szenarien, 2 Mindestbestandsproben und Matrix-GUI). Separate Aggregationsproben weiterhin 7 statt 3 und 2 statt 1. Gutschriftentests binden tatsächlichen _quantity_exceeds-Helper; zwei zusätzliche Regressionen zu Pack- und Batchmengen unter UoM-Rundung. Lokal Ausgang 7 Errors reproduziert, Kandidat 16/16; bei Rücktausch auf alten gerundeten Vergleich beide neuen Tests negativ. Keine operative Codeänderung, Modulversion unverändert, Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung. [Nachweis](docs/NATIVE_NTG_REFUND_TEST_CI_2026-12-21.md).


### 21.12.2026 – Mischbestellung: zusätzlicher nativer Abnahmetest (Testpaket, Modul unverändert)

Ausgang `411f6ce5d3de238c05d14a7426b190aa4a008706`: Schnelltests 50774882787 success, Python-Joblog 1998 Tests. Bestehende synthetische Mischbestellung (2 Projekt + 5 Lager) prüft nun persistente exakte Mengen/Snapshots, Teil-/Restzugang und freie Retoure; separate streng ausgewertete Zielprobe verlangt eine native Zeile nach kompatibler Entwurfszusammenführung. 20 isolierte lokale Tests bestanden (7 Snapshot- und 13 Logauswertungs-Tests); nativer Ausschnitt Syntax bestanden, Kandidaten-CI und Enterprise/GUI offen. Keine operative Aggregation, keine historische oder produktive Datenänderung. [Nachweis](docs/NATIVE_MIXED_AGGREGATION_EVIDENCE_2026-12-21.md).


### 21.12.2026 – 19.0.5.178.242: Wareneingang an aktuelle Konditionen und Materialzuordnungen binden

Ausgang `eba5c2388c25cf90befb08c77769813d2dab3e71`: Schnelltests 50786471241 und Community 50786471388 success; gelesene Logs 2008 Python, 21 JS, 444 reguläre native Tests, 8 PostgreSQL, zwei Mindestbestandsproben. Separate Aggregationsproben 7 statt 3, projektübergreifend 2 statt 1 sowie Mischbestellung 2 statt 1. Der operative Wareneingangssnapshot enthält nun einen Fingerabdruck der aktuellen Konditionen und persistenten Materialzuordnungen; veraltete Dialoge bei Ansichtswechsel/Wiederherstellen/Buchung abgewiesen. 5 isolierte lokale Tests bestanden, bestehende native Teil-/Restzugangsregression erweitert, Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Änderung und keine native Aggregation. [Nachweis](docs/NATIVE_RECEIPT_COMMERCIAL_SNAPSHOT_19.0.5.178.242.md)


### 21.12.2026 – 19.0.5.178.243: unveränderlicher serverseitiger Wareneingangs-Prüfstand

Ausgang `65ee5fa3fa1ff0c52b9e239d966ad73ecbb90ac6`: Schnelltests 50795519455 und Community 50795519440 success; gelesene Logs 2013 Python, 444 reguläre native Tests, 8 PostgreSQL, 4 reale ORM-Parallelfälle, 2 Mindestbestandsproben. Separate Aggregationsproben 7 statt 3, 2 statt 1 und Mischbestellung 2 statt 1. Snapshot, Materialidentität und Dialogmitgliedschaft sind nun ausschließlich serverseitig erzeugbar und nicht über ORM/RPC umschreibbar; reguläre Lieferscheindaten und Liefermengen bleiben editierbar. 10 isolierte Guard-Tests lokal bestanden, native Teil-/Restzugangsregression erweitert; Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Änderung und keine native Aggregation. [Nachweis](docs/NATIVE_RECEIPT_REVIEW_GUARD_19.0.5.178.243.md)

### 21.12.2026 – Native CI-Korrektur zu 19.0.5.178.243 (Testpaket)

Ausgang `cb427f73c77773ac5d9e0697d0b57b50efe35a68`: Schnelltests 50805842997 success (2024 Python, 21 JS laut Joblogs), Community 50805842962 failure (0 Failures, 5 Errors von 444 nativen Tests). Zwei alte Manipulationsproben erzeugen geschlossene Dialogzeilen direkt, drei Verpackungs-/Rollenproben ändern die Einheit direkt; alle werden nun bereits vom neuen serverseitigen Guard erwartungsgemäß abgewiesen. Die Tests verlangen diese frühere Ablehnung und prüfen unverändert die unabhängige Buchungssperre mittels eng begrenzter Test-Injektion, die vor dem Buchungsaufruf endet. Keine Änderung der operativen Geschäftslogik, keine Abschwächung der Sperre oder Testauswahl. Acht isolierte Guard-Prüfungen lokal erfolgreich, Git-Blob des Guards identisch; Syntax der neuen Testfragmente bestanden. Native Kandidaten-CI und Enterprise/GUI offen. Aggregation weiterhin nicht umgesetzt; separate Diagnosen im fehlgeschlagenen Lauf nicht erreicht. Keine historische oder produktive Datenänderung. [Nachweis](docs/NATIVE_RECEIPT_REVIEW_GUARD_CI_2026-12-21.md).


### 21.12.2026 – 19.0.5.178.244: direkte Auslieferungslager im Kundenlieferschein

Ausgang `4df88539ab2b18c587dbd80b7b09e28ded4a5ff7`: Schnelltests 50814571674 und Community 50814571648 success, 2024 Python, 444 native Tests, 8 PostgreSQL-Tests, 4 reale ORM-Szenarien, beide Mindestbestandsproben und Matrix-GUI erfolgreich. Separate Aggregationsproben 7 statt 3, 2 statt 1 und Mischbestellung 2 statt 1 weiterhin negativ. Lieferentwurf zeigt nur direkt zulässige Lager, übernimmt genau eine eindeutige Option, bewahrt gültige manuelle Auswahl und weist ungültige Lager auch serverseitig ab. 13 lokale isolierte Prüfungen bestanden, bestehende native Regression erweitert; neue CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung. [Nachweis](docs/CABINET_DELIVERY_WAREHOUSE_SELECTION_19.0.5.178.244.md).


### 21.12.2026 – 19.0.5.178.245: verteilerbezogene Fertigproduktauswahl im Lieferentwurf

Ausgang `32d31beddfb1ff2b07a2e206abf2e14c730e1032`: Schnelltests [50828257804](https://github.com/spreyer-prog/sab-p/actions/runs/50828257804) und Community [50828257844](https://github.com/spreyer-prog/sab-p/actions/runs/50828257844) completed/success; gelesene Logs: 2037 Python, 21 JS, 444 reguläre native Tests, 8 PostgreSQL, zwei Mindestbestandsproben sowie Community-Matrix-GUI PASS. Drei getrennte Aggregationsproben weiter negativ (7 statt 3, 2 statt 1, Mischbestellung 2 statt 1). Die operative Auswahl im Kundenlieferentwurf verwendet jetzt verteilerbezogene zulässige Fertigprodukte einschließlich Stückeinheit, Ausschluss der tatsächlichen Materialartikel/Gehäuse und bereits durch nicht stornierte Lieferbewegungen festgelegter Produktidentität. Fehlende/ungültige Produktzuordnung wird angezeigt; Mengenbearbeitung nur bei gültiger Auswahl. Bestehende verbindliche Serverprüfung und Buchungslogik unverändert. 13 lokale isolierte Prüfungen der Kandidatenmethoden bestanden, native bestehende Regression erweitert; neue CI und Enterprise-/GUI-Abnahme offen. Keine historische oder produktive Datenänderung, keine native Aggregation. [Nachweis](docs/CABINET_FINISHED_PRODUCT_SELECTION_19.0.5.178.245.md)

### 21.12.2026 – 19.0.5.178.246: aktuelle Auslieferungsroute im Kundenlieferentwurf

Ausgang `627d7e863942ac4e50c0ea061efef668677102ed`: Schnelltests [50840367842](https://github.com/spreyer-prog/sab-p/actions/runs/50840367842) und Community [50840367855](https://github.com/spreyer-prog/sab-p/actions/runs/50840367855) completed/success; gelesene Logs: 2050 Python, 21 JS, 444 native Tests, 8 PostgreSQL, 4 reale ORM-Fälle, 2 Mindestbestandsproben und Community-Matrix-GUI erfolgreich. Drei separate Aggregationsproben weiter negativ (7 statt 3, 2 statt 1, Mischbestellung 2 statt 1). Gemeinsame operative Prüfung offener Kundenlieferentwürfe sperrt jetzt auch nicht mehr zulässige Lager-/Kundenroute, Material-/Gehäuseidentität und fremde Bewegungsketten vor Druck und erneuter Reservierung. Historische Belege und Rücknahmen bleiben im vorhandenen Pfad. 11 isolierte Prüfungen bestanden, 14 fehlgeschlagene Assertions/Subtests am Ausgangscode; native Regression erweitert, Kandidaten-CI und Enterprise/GUI offen. Keine historische oder produktive Datenänderung, keine native Aggregation. [Nachweis](docs/CABINET_DRAFT_ROUTE_REVIEW_19.0.5.178.246.md).


### 21.12.2026 – 19.0.5.178.246: Korrektur der isolierten Lieferentwurf-Regression

Ausgang `5cf819d2845c5fe9240d2e529bb09a113336d194`: Schnelltests 50852079096 sieben Errors bei 2061 Tests (veraltete Fixture, Integer statt Lieferadressdatensatz); Community 50852079077 success, 444 native Tests, 8 PostgreSQL, 4 reale ORM-Parallelfälle, 2 Mindestbestandsproben und Community-Matrix-GUI PASS. Drei separate Aggregationsproben weiterhin negativ. Lokale Übernahme der bestehenden neun Tests und tatsächlichen Modellmethoden: 7 Errors reproduziert, nach Fixture-Anpassung 9/9 bestanden; Geschäftslogik und Version unverändert. Neue CI, Odoo.sh/GUI-Abnahme offen. Keine historische oder produktive Datenänderung. [Nachweis](docs/CABINET_DRAFT_ROUTE_REVIEW_CI_2026-12-21.md).


### 21.12.2026 – Native GUI-Historienprüfung (Modul 19.0.5.178.246 unverändert)

Ausgang `b9fb9eb3534c4d68e39f8fcefac6dfb38866fbc2`: Schnelltests 50862948866 success (2.061 Python, 21 JavaScript). Bestehender isolierter Community-Browserlauf um native Historienabnahme für synthetisches Projekt und Auftrag erweitert: eingeklappt, keine rechte Chatter-Spalte, tatsächliche interne Notiz und native Nachrichtenbuttons beim Öffnen, danach Einklappen. Lokaler Chromium-Helfer positiv und Negativkontrolle erfolgreich; neue echte GUI noch nicht ausgeführt, keine Enterprise-Abnahme. Kein Modellcode geändert; Aggregation weiter offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/LIVE_FORM_HISTORY_GUI_2026-12-21.md).

## Kaufmännische Auftragsbestätigung · erste operative Umsetzung .541 / Abnahme offen · 01.01.2027

Nach der Kundenbestellung eine eigenständige, versionierte Auftragsbestätigung auf Basis des tatsächlich beauftragten Angebots erzeugen. Bestellnummer und Bestelldatum, Kunden- und Projektdaten, Hauptauftrag, freigegebene Nachträge, Verteiler mit Positionen, Mengen, Einheiten, vereinbarte Einzelpreise, Rabatte, Nettosummen, Steuer und Brutto sowie Zahlungsbedingungen, Lieferort und Termine aus dem bestätigten Stand übernehmen. Abweichungen zur Kundenbestellung vor der Freigabe aufzeigen. Freigabe, versendetes PDF und Kundenbestätigung nachvollziehbar archivieren. Bei einer Änderung bleibt der alte Stand erhalten.

Die Anzahl enthaltener Anlieferungen und die vereinbarte Netto-Pauschale je weiterer Lieferung oder ein offener Preis gehören ausdrücklich aufs Bestätigungsschreiben. Ein bestätigter Ausgangslieferschein zählt als eine Tour, unabhängig von der Anzahl Verteiler. Bestätigung, ausgelieferte und abgerechnete Lieferscheine sowie offene Zusatzkosten je Auftrag abgleichen. Abnahmefälle mit UV 5 und UV 66 auf einem und auf zwei Lieferscheinen, geänderter Freimenge, nachträglich vereinbartem Preis und optionaler Schlussrechnung durchführen.

Erste operative Umsetzung .541: versionierte Bestätigung mit Vertragsvorschau, manuellem Kundenbestellabgleich, expliziter Freigabe und festgeschriebenem PDF; Versand und Kundenbestätigung werden als tatsächliche externe Nachweise dokumentiert, nicht automatisch ausgeführt. Native CI, tatsächliche PDF-Erzeugung, Rollen-/Enterprise-GUI sowie automatische Belegübernahme und Versandintegration offen. [Paketnachweis](docs/CUSTOMER_ORDER_CONFIRMATION_19.0.5.178.541.md).


### 01.01.2027 – .542: PDF-Nachweise zur kaufmännischen Auftragsbestätigung

Original-Kundenbestellung, Versandnachweis und Kundenantwort können unmittelbar an ihrer AB-Version als PDF archiviert werden; phasenbezogene unveränderliche Nachweise, keine automatische E-Mail/Beauftragung. Native .541 nach Importkorrektur grün; neue native/Enterprise-Abnahme offen. [Nachweis](docs/CUSTOMER_ORDER_CONFIRMATION_EVIDENCE_19.0.5.178.542.md).

### 01.01.2027 – .543: kontrollierter AB-Versand

Explizite Einzeladresse, nativer Mailauftrag mit festgeschriebenem PDF, Status und separate SMTP-Quittierung; keine Doppelmail und keine automatische Kundenbestätigung. Native Kandidatenabnahme offen. [Nachweis](docs/CUSTOMER_ORDER_CONFIRMATION_MAIL_19.0.5.178.543.md).


### 01.01.2027 – .544: Kundenbestellung getrennt vom genehmigten NTG-Vertragsumfang abgleichen

Die AB erlaubt den ausdrücklichen Abgleich der Original-Kundenbestellung nur mit dem Hauptauftrag, wenn zusätzliche Nachträge bereits getrennt und verbindlich dokumentiert sind. Gesamtvertrag einschließlich NTG bleibt unverändert im archivierten PDF, Haupt-/NTG-Netto werden getrennt ausgewiesen. Ohne dokumentierte Nachträge kein separater Umfang; ungeklärte Betragsdifferenzen bleiben gesperrt. [Nachweis](docs/CUSTOMER_ORDER_CONFIRMATION_SCOPE_19.0.5.178.544.md).


### 02.01.2027 – .545: Bestellabgleich bei geänderten AB-Eingaben erneut prüfen

Änderung von Bestellnummer, Datum, Bestellumfang, Nettobetrag oder PDF-Nachweis setzt den früheren Abgleich zurück, auch serverseitig. Vollständige erneute ausdrückliche Prüfung im selben Schreibvorgang möglich; historische freigegebene Belege unverändert. Kundenbestellwert auf neuem PDF getrennt vom Gesamtvertrag sichtbar. [Nachweis](docs/CUSTOMER_ORDER_CONFIRMATION_RECHECK_19.0.5.178.545.md).


### 02.01.2027 – .546: veralteten AB-Entwurf mit Bestellnachweis aktualisieren

Explizite Neuauflage nach Vertragsänderung, bisheriger Entwurf bleibt verworfen erhalten; Bestellnachweis und Eingaben übernommen, kaufmännischer Abgleich muss neu erfolgen. Keine Änderung am verbindlichen Auftrag, keine automatische Freigabe oder E-Mail. [Nachweis](docs/CUSTOMER_ORDER_CONFIRMATION_REFRESH_19.0.5.178.546.md).


### 02.01.2027 – .547: AB-Entwurfswechsel mit explizitem Status-Flush

Native .546-Regression meldet UniqueViolation am Ein-Entwurf-Index (1 Fehler von 693 Tests). Alter Entwurf wird vor Neuanlage innerhalb des bestehenden Savepoints explizit persistiert. Eindeutigkeitsindex unverändert, native Kandidatenabnahme offen. [Nachweis](docs/CUSTOMER_ORDER_CONFIRMATION_REFRESH_FLUSH_19.0.5.178.547.md).


### 02.01.2027 – .548: archivierte Auftragsbestätigung direkt öffnen und echte PDF-Abnahme

Direkter Download des unveränderlichen AB-PDFs aus Bestätigung und Historie, keine neue Dokumenterzeugung, keine Mail. Bestehende Community-GUI-Prüfung um tatsächlichen PDF-Render und bytegenauen HTTP-Download mit kaufmännischer Rolle erweitert. [Nachweis](docs/CUSTOMER_CONFIRMATION_ARCHIVE_DOWNLOAD_19.0.5.178.548.md).


### 02.01.2027 – .549: aktuelle AB öffnen, Korrektur ausdrücklich erstellen

Tatsächliche Community-PDF-Erzeugung und bytegenauer Archivdownload aus .548 bestätigt. Normale AB-Aktion öffnet Entwurf oder unveränderte freigegebene Version statt neuer Doppelentwürfe; bewusste Korrektur mit Bestellnachweisen und neuem Abgleich, geänderter Vertragsstand als neue Version. [Nachweis](docs/CUSTOMER_CONFIRMATION_REOPEN_19.0.5.178.549.md).


### 02.01.2027 – .550: aktueller Liefer- und Abrechnungsstand unmittelbar in der AB

Aktuelle Freitouren, gebuchte Anlieferungen, Zusatzlieferungen und deren Abrechnungsstatus sowie belegbare offene Zusatztransportkosten separat neben dem unveränderlichen AB-Vertragsstand. Direkter Einstieg in vorhandene auftragsbezogene Lieferscheinliste; keine neue Buchungslogik, historische PDFs unverändert. [Nachweis](docs/CUSTOMER_CONFIRMATION_DELIVERY_PROGRESS_19.0.5.178.550.md).


### 02.01.2027 – .551: AB-Nachfolgeversion mit Bestellnachweis und Vorversionsbezug

Bei geändertem Vertragsstand nach bereits freigegebener AB bleiben die ursprünglichen Bestellnachweise bei gleichem Kunden-/Bestellbezug in der neuen Version verfügbar. Neue Version verweist auf die Vorversion; erneuter Abgleich zwingend, Versand und Freigabe nicht übernommen. Geänderte Kunden-/Bestellidentität führt zu neuem unbefülltem Abgleich. Historische PDFs unverändert. [Nachweis](docs/CUSTOMER_CONFIRMATION_SUCCESSOR_EVIDENCE_19.0.5.178.551.md).


### 02.01.2027 – .552: Geschäftspartnerbindung der Kundenportal-Freigaben

Kundenstatus, Dokumente und Fotos bleiben an den ausdrücklich freigegebenen Geschäftspartner gebunden, auch bei geändertem übergeordnetem Kundenkontakt. Unbelegte Altfreigaben benötigen eine neue ausdrückliche Freigabe; kein automatischer Historieneingriff. Einheitliche Prüfung in Portalübersicht, Detail und direktem Download. [Nachweis](docs/PORTAL_CUSTOMER_RELEASE_SCOPE_19.0.5.178.552.md).


### 02.01.2027 – .553: Kundenstatus aus vollständigem Verteiler-/Netto-Lieferumfang

Der interne Statusvorschlag berücksichtigt sämtliche bestätigten Hauptaufträge und jeden beauftragten Verteiler einschließlich noch fehlender Stücklisten/Fertigungsaufträge. Versandbereit erst nach gültiger Auslieferungsfreigabe aller Verteiler, ausgeliefert nur bei vollständig nachgewiesener Netto-Lieferung ohne offene Rücknahmen. Kein automatisches Veröffentlichen; unvollständiger/uneinsichtiger Stand wird erklärt. [Nachweis](docs/PORTAL_CUSTOMER_MILESTONE_SCOPE_19.0.5.178.553.md).

### 02.01.2027 – .554: belastbarer Projektphasen-Vorschlag bei Teilfertigung

Im internen Kundenstatus bestimmt der früheste belegte Stand aller beauftragten Verteiler den Teilstand, nicht der fortgeschrittenste einzelne Fertigungsauftrag. Fertig-/Freigabeumfang wird als Anzahl angezeigt; uneindeutige Alt-/Mehrfachzuordnungen erfordern manuelle Prüfung. Keine automatische Veröffentlichung. [Nachweis](docs/PORTAL_CUSTOMER_PROJECT_PHASE_19.0.5.178.554.md).


### 02.01.2027 – .555: frühester offener Arbeitsbereich statt vorgezogener Arbeitsschritte

Interner Kundenstatus berücksichtigt je begonnenem Verteiler offene/pausierte Arbeitsschritte anhand der tatsächlichen Arbeitsbereich-Codes, nicht anhand eines bereits abgeschlossenen späteren Schritts. Nicht eindeutig klassifizierbare Arbeitsbereiche erfordern manuelle Prüfung. Keine automatische Veröffentlichung. [Nachweis](docs/PORTAL_CUSTOMER_OPEN_PRODUCTION_PHASE_19.0.5.178.555.md).


### 02.01.2027 – .556: veröffentlichter Kundenstatus und interner Abgleich

Kundenstatusliste und Formular kennzeichnen abweichende, nicht nachweisbare und nicht mehr kundengültige Freigaben. Der interne Stand kann ausdrücklich neu geladen werden; ein identischer Vorschlag entzieht die bestehende Freigabe nicht. Nicht eindeutige Vorschläge werden ohne Teiländerung mit Warnung abgewiesen. Keine automatische Kundenveröffentlichung oder Buchung. [Nachweis](docs/PORTAL_CUSTOMER_STATUS_REVIEW_19.0.5.178.556.md).


### 02.01.2027 – .557: belastbarer Kundenfreigabenachweis und vollständige Vorprüfung

Status, Dokumente und Fotos: letzter Freigabezeitpunkt und Bearbeiter sind serverseitig geschützt und nach Rücknahme einsehbar; gemischte Auswahlen werden vor der ersten Freigabe vollständig geprüft. Ohne Lagerrechte keine möglicherweise falsche Rückstufung einer Auslieferung auf versandbereit. Keine automatische Veröffentlichung oder Benachrichtigung. [Nachweis](docs/PORTAL_CUSTOMER_RELEASE_AUDIT_19.0.5.178.557.md).

### 02.01.2027 – .558: Einzelnachweis der Lieferscheine und Transportkosten in der AB

Aktuelle Tourenliste mit Lieferscheinnummer, Liefertag, Vertragsumfang, Abrechnungsstatus und separat geprüftem Transportrechnungsbezug. Offene Lieferentwürfe und Rücknahmen zählen nicht als neue Touren; offener Transportbetrag muss exakt zu den unbelegten zusätzlichen Touren passen. Kein Eingriff in Buchungen oder archivierte AB. [Nachweis](docs/CUSTOMER_CONFIRMATION_TRIP_LEDGER_19.0.5.178.558.md).

### 02.01.2027 – .559: eindeutige Identität bei Auftragsbestätigungen

Kundenbestellnachweise nur bei belegtem gleichem Auftrag, Firma, Kunden-, Rechnungs-/Lieferpartner und Währung übernehmen; Freigabe/erneuter Versand alter Quellen ohne Identitätsnachweis erfordern aktuelle Version, historische PDF unverändert. [Nachweis](docs/CUSTOMER_CONFIRMATION_RECORD_IDENTITY_19.0.5.178.559.md).

### 02.01.2027 – .560: auftragsbezogene Angebotsbedingungen in der kaufmännischen AB

Leistungsbeschreibung, Lieferzeit, Zahlungsangabe, Vorbehalte und weitere Bedingungen aus den gespeicherten Auftragsfeldern werden im neuen AB-Snapshot sowie im PDF sichtbar. Keine Übernahme der heutigen veränderlichen gemeinsamen Druckvorlage als angeblich historische Kundenvereinbarung; Originalangebot und Kundenbestellung sind ausdrücklich zu vergleichen. Bei vorherigem Snapshot ohne nun vorhandene Bedingungen ist eine neue AB-Version mit erneutem Abgleich erforderlich. Archivierte PDFs unverändert. [Nachweis](docs/CUSTOMER_CONFIRMATION_ORDER_CONDITIONS_19.0.5.178.560.md).
