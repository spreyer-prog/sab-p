# SAB-P Suite – Leitfaden Gesamtstand

Grundstand: 20.08.2026; Materialworkflow und Entwicklungsrhythmus präzisiert am 07.12.2026.

Dieser Leitfaden ist die verbindliche fachliche Reihenfolge für die weitere Entwicklung der SAB-P Suite. Neue Anforderungen, Screenshots, Excel-/PDF-/Word-Dateien und sonstige Vorlagen werden zuerst analysiert und anschließend in diesen Leitfaden oder einen eindeutig verlinkten Sammelstand übernommen. Erst danach wird die Funktion implementiert.

## 1. Grundregel zur weiteren Entwicklung

Die Entwicklung erfolgt selbstständig in vollständigen, kontrollierbaren Funktionspaketen. Zusammengehörige Modell-, Oberflächen-, Test- und Dokumentationsänderungen werden zuerst lokal geprüft und anschließend gemeinsam committed und gepusht. Unnötige Einzelpushes und wiederholte Builds für Kleinständerungen entfallen. Der Nutzer muss nicht jeden weiteren Entwicklungsschritt erneut anstoßen.

### Priorität

**Vorrang seit 10.12.2026:** zuerst die fünf konkret gemeldeten Benutzerkorrekturen gemäß [Benutzerabnahme](BENUTZERABNAHME_2026-12-10.md) vollständig umsetzen und prüfen, danach die übrige Roadmap.

Verbindliche Priorität ist **zuerst die vollständige fachliche Umsetzung aller vom Nutzer übergebenen technischen Anforderungen und Prozessschritte**. Ein grüner Build ist wichtig, darf aber nicht dazu führen, dass fachlich noch offene Anforderungen zurückgestellt, vereinfacht oder entfernt werden.

Reihenfolge:

1. neue Anforderung oder Datei analysieren und dauerhaft dokumentieren,
2. fachlich richtige Stelle im Gesamtprozess bestimmen,
3. Funktion vollständig umsetzen,
4. Abhängigkeiten zu bereits umgesetzten Funktionen berücksichtigen,
5. danach technische Fehler, Migrationen, Tests und Odoo.sh-Build systematisch bereinigen,
6. am Ende muss sowohl der Leitfaden vollständig umgesetzt als auch der Build grün sein.

Ein Buildfehler wird sofort behoben, wenn er die weitere Entwicklung technisch blockiert. Andernfalls bleibt die fachliche Gesamtumsetzung vorrangig.

Die Reihenfolge dieses Leitfadens darf nicht durch neue Einzelwünsche verloren gehen. Neue Anforderungen werden an der fachlich richtigen Stelle ergänzt, ohne bereits festgelegte Prozessschritte zu verdrängen.

Für jede neu bereitgestellte Datei oder Maske gilt verbindlich:

1. Datei/Maske analysieren.
2. Zweck und Prozessstelle bestimmen.
3. alle sichtbaren Felder, Auswahlwerte, Pflichtfelder und Ausgaberegeln erfassen.
4. Datenquelle jedes automatisch vorzufüllenden Feldes festlegen.
5. festlegen, ob die Ausgabe pro Projekt, Verteilung oder physischem Schrank erfolgt.
6. Druckanzahl, Reihenfolge, Revision und Wiederholungsdruck festlegen.
7. Ergebnis im Repository dokumentieren.
8. erst danach programmieren.

Dadurch bleiben die aus einer hochgeladenen Vorlage gewonnenen Anforderungen dauerhaft im Projekt dokumentiert und müssen nicht erneut fachlich hergeleitet werden.

## 2. Oberflächenstruktur der SAB-P Suite

Der Benutzer arbeitet möglichst vollständig innerhalb der SAB-P Suite. Odoo-Standardmodelle werden im Hintergrund verwendet, aber über SAB-P-Menüs und SAB-P-Actions geöffnet.

Hauptbereiche:

1. Projekte
2. Kalkulation / Kalkulationsdatenbank
3. Einkauf / Lager
4. Technik
5. Mitarbeiter
6. Einstellungen

Unter Technik gehören mindestens:

- Fertigungsaufträge
- Gesamt- und Einzelstücklisten
- Fertigungsunterlagen / Fertigungsdruck
- Typenschilder
- Protokolle
- spätere Revisions- und Enddokumentation

## 3. Verbindliche Gesamtprozess-Reihenfolge

### Phase A – Angebot und Auftrag

1. Projekt anlegen.
2. Angebot kalkulieren.
3. Mengen von Bauteilen und Positionen vollständig berücksichtigen.
4. MwSt. aus den hinterlegten Kalkulations-/Steuereinstellungen übernehmen.
5. Solange der Vorgang nur Angebot ist, bleiben Material- und Beschaffungsfortschritt in der Projektliste leer.
6. Angebot freigeben und versenden.
7. Auftrag erhalten / Verkaufsauftrag bestätigen.

Für Schaltplan-Angebote sind am Schrankkopf ausschließlich LV-Position und
Schaltschrankname einzugeben. Bearbeitbare Kalkulationszellen sind hellgrau,
die nicht bearbeitbare Schrankabschlusszeile durchgehend grau. Verbindliche
Details und Abnahme: [Schrankzeilen vom 09.12.2026](SCHALTPLAN_SCHRANKZEILEN_2026-12-09.md).

### Phase B – Technik und Stücklistenfreigabe

8. Materialvorschläge aus dem beauftragten Angebot je Verteiler/Schaltschrank erzeugen und die Angebots-EK-Basis unveränderlich sichern.
9. Technik bearbeitet Komponenten, Lieferantenartikel und Mengen; sie darf Positionen ergänzen und entfernen. Der Vergleich zum Angebot ist je Position, Schrank und Projekt sichtbar.
10. Technik prüft die Einzelstücklisten und gibt sie frei; Artikel, Mengen, EK, Bearbeiter und Zeitpunkt bilden einen festen Referenzstand.
11. Ausgewählte freigegebene Schränke zu einer Einkaufs-Gesamtstückliste zusammenfassen und ausdrücklich an den Einkauf übergeben.
12. Einkauf darf das freigegebene Material weiter optimieren, austauschen und mengenmäßig ändern. Kostenabweichungen zu Angebot und Technikstand sowie die Wirkung der aktuellen Änderung werden angezeigt. **Keine pauschale zweite Technikfreigabe.** Artikelampel und Bestellfreigabe bleiben getrennte Regeln. Bestehende gebuchte Bestell-/Lager-/Fertigungsabläufe werden nicht rückwirkend überschrieben.

Diese Reihenfolge ersetzt für den neuen Schrankablauf die frühere optionale Einzelstücklistenprüfung. Verbindliche Details: `TECHNISCHE_MATERIALAUSWAHL_NACH_AUFTRAG_2026-12-07.md`; Implementierungsstand: `MATERIAL_WORKFLOW_19.0.5.118.0.md`; anschließende Bestellweg-/Testkorrekturen und aktuelle Prüflücken: `MATERIAL_WORKFLOW_FIX_19.0.5.119.0.md`.

### Phase C – Materialbedarf und Lagerprüfung

13. Materialanforderung/Beschaffungspaket erzeugen.
14. Bedarf je Projekt und Verteiler erhalten.
15. realen Odoo-Lagerbestand prüfen.
16. bereits für andere Projekte reservierte Mengen berücksichtigen.
17. für das Projekt verfügbare Menge reservieren.
18. tatsächlichen Fehlbestand ermitteln.
19. Mindestbestand separat prüfen.
20. Ohne hinterlegten Mindestbestand darf nur der reale Fehlbestand bestellt werden.
21. Bei unterschrittenem Mindestbestand muss der Benutzer ausdrücklich entscheiden, ob zusätzlich bis zum Mindestbestand aufgefüllt wird.
22. Verpackungseinheiten und Mindestbestellmengen des Lieferanten sind als Einkaufshinweis zu berücksichtigen; sie dürfen den realen Projektfehlbestand nicht ungefragt erhöhen.

### Phase D – Bestellvorschlag und Bestellung

Fehlt im Einkauf ein gültiger Lieferant, fragt der Bestellvorgang unmittelbar
**„Lieferanten jetzt zuordnen?“**. Nach Bestätigung öffnet sich die Zuordnung
für die bereits gewählten Artikel, anschließend der Lieferanten-/Preisvergleich.
Der Einkauf kann diese Zuordnung auch direkt in der Gesamtmaterialliste öffnen.
Die Stammdatenzuordnung allein ändert keine bestehenden Bedarfe, Bestellungen
oder Freigaben. Details: [Lieferantenzuordnung](LIEFERANTENZUORDNUNG_IM_EINKAUF_2026-12-09.md).

23. Fehlbestände nach dem tatsächlichen Lieferanten gruppieren.
24. je Lieferant einen Bestellvorschlag erzeugen.
25. Projekt, Verteiler/Schaltschrank und Ursprungsposition an jeder Bestellposition erhalten.
26. Bestellvorschlag durch Einkauf prüfen und bearbeiten.
27. Bestellung zur Freigabe vorlegen.
28. Bestellfreigabe durch getrennte Rolle/Freigeber.
29. aus dem SAB-P-Prozess eine echte Odoo-`purchase.order` erzeugen bzw. verwenden.
30. Bestellung aus der SAB-P Suite versenden/drucken.
31. doppelte Bestellung derselben Bedarfsposition technisch verhindern.

### Phase E – Lieferanten-Auftragsbestätigung und Terminverfolgung

32. Lieferanten-Auftragsbestätigung erfassen.
33. AB-Nummer, AB-Datum und Originaldokument speichern.
34. bestätigten Preis, bestätigte Menge und bestätigten Liefertermin je Position erfassen.
35. Abweichungen zur Bestellung sichtbar machen.
36. Liefertermine überwachen.
37. überfällige Positionen anzeigen.
38. Lieferanten-Erinnerung/Nachfrage auslösen und protokollieren.
39. Auswirkungen auf Projekt und Verteiler sichtbar halten.

### Phase F – Wareneingang

40. echte Odoo-Wareneingänge (`stock.picking`) verwenden.
41. Lieferanten-Lieferscheinnummer und Lieferscheindatum erfassen.
42. Lieferschein als Datei/Scan am Wareneingang speichern.
43. tatsächlich gelieferte Menge je Position buchen.
44. Teilwareneingänge zulassen.
45. bei Teillieferung einen echten Odoo-Rückstand/Backorder für die Restmenge erzeugen.
46. jede weitere Teillieferung erhält ihren eigenen Lieferscheinbezug.
47. Mehr-/Minderlieferungen sichtbar machen.
48. beschädigte oder falsche Ware kennzeichnen.
49. Lieferantenrücksendung über Odoo-Lagerprozess ermöglichen.
50. Projekt- und Verteilerzuordnung durch alle Lagerbewegungen erhalten.

### Phase G – Einlagerung und Kommissionierung

51. Wareneingang in den tatsächlichen Odoo-Lagerbestand buchen.
52. eingegangene projektbezogene Ware automatisch/gezielt reservieren.
53. Kommissionierung je Materialanforderung und Verteiler durchführen.
54. Odoo-Lagerbewegung für die tatsächliche Materialausgabe verwenden.
55. nicht verwendetes Material zurückbuchen können.
56. Inventur, Umlagerung, Bestandskorrektur, Ausschuss/Schwund und Rückgaben müssen nachvollziehbar bleiben.

### Phase H – Eingangsrechnung und kaufmännischer Abschluss

57. Lieferantenrechnung als echte Odoo-Eingangsrechnung (`account.move`) erzeugen/erfassen.
58. Rechnungsnummer, Rechnungsdatum, Liefer-/Leistungsdatum, Zahlungsziel, Steuer, Netto, Brutto und Skonto erfassen.
59. Rechnung mit Bestellung und Wareneingang verknüpfen.
60. Drei-Wege-Abgleich durchführen: Bestellung ↔ Wareneingang ↔ Eingangsrechnung.
61. Preis-, Mengen- und Steuerabweichungen vor Freigabe sichtbar machen.
62. doppelte Lieferantenrechnungen verhindern/erkennen.
63. Gutschriften und Rechnungskorrekturen unterstützen.
64. Zahlungsstatus und Fälligkeit sichtbar machen.
65. Bestellung erst kaufmännisch abschließen, wenn offene Lieferungen, Rückstände, Retouren und Rechnungsabweichungen geklärt sind.

## 4. Fertigung

66. Fertigungsauftrag je vorgesehenem Fertigungsumfang erzeugen.
67. Materialstatus und Kommissionierungsstatus müssen vor bzw. während der Fertigung sichtbar sein.
68. Fertigungsschritte, Bearbeiter, Start/Pause/Fertigmeldung und Prüfung protokollieren.
69. Physische Schränke/Verteiler müssen eindeutig identifizierbar sein.
70. Bei einer Menge größer 1 eines Schrankprodukts entstehen getrennte physische Schrankinstanzen.

## 5. Fertigungsdruck und Typenschild

Dieser Abschnitt wird durch `docs/FERTIGUNGSDRUCK_TYPENSCHILD_SAMMELSTAND.md` konkretisiert.

71. Fertigungsdruck wird unter **SAB-P Suite → Technik → Fertigungsunterlagen/Fertigungsdruck** geführt.
72. Ein physischer Schrank erhält einen eigenen Typenschilddatensatz und einen eigenen Typenschildausdruck.
73. **Die Schrankmenge ist gleichzeitig die Druckmenge aller als „pro physischem Schrank“ definierten Dokumente. Beispiel: Schrankmenge 3 = drei physische Schrankinstanzen = drei Typenschilder und drei Ausgaben jedes schrankbezogenen Pflichtdokuments.**
74. Typenschilddaten werden möglichst aus Projekt, Auftrag, Verteilung, physischer Schrankinstanz und dem verwendeten Schrankprodukt vorbelegt.
75. Schrankprodukt erhält Stammdaten für Typenschild/Schrankdaten.
76. Fehlende oder widersprüchliche Pflichtdaten müssen vor Druck angezeigt werden.
77. Fehlt eine automatische Zuordnung, muss ein Auswahl-/Bearbeitungsfenster die manuelle Auswahl eines Schrankprodukts und die Ergänzung technischer Daten erlauben.
78. Manuelle projektspezifische Änderungen dürfen nicht ungefragt den Produktstamm verändern.
79. Drucke werden als Snapshot/Revision gespeichert, damit spätere Stammdatenänderungen alte Ausdrucke nicht verändern.

Vorgemerkte Typenschildfelder:

- Auftragsnummer
- Projektnummer
- Projekt
- Kunde
- Bearbeiter
- Liefertermin
- Verteilung
- Schrankposition / laufende Schranknummer
- Schranktyp
- Typenbezeichnung
- Baujahr
- DIN EN 61439
- Normteil
- Bemessungsspannung
- Bemessungsstrom
- Frequenz
- Sammelschienenstrom
- Schutzklasse
- IP-Schutzart

## 6. Protokolle nach/bei Fertigung

Dieser Abschnitt wird durch `docs/PROTOKOLLERSTELLUNG_SAMMELSTAND.md` konkretisiert.

80. Unter Technik gibt es einen eigenen Reiter **Protokolle**.
81. Protokolle werden projektbezogen gestartet, aber verteiler-/schrankbezogen erzeugt.
82. Projekt- und Kundendaten werden automatisch vorausgefüllt.
83. Die Verteiler werden aus dem Auftrag/Projekt eingelesen und einzeln auswählbar dargestellt.
84. Dokumente werden je Verteiler bzw. je physischem Schrank gemäß Dokumentdefinition erzeugt.
85. Dokumenttyp bestimmt die Pflichtfelder und das Drucklayout.
86. Konformitätserklärung wird für jeden Verteiler separat erzeugt; sofern die Dokumentdefinition auf physischem Schrank basiert, gilt zusätzlich die Schrankmenge als Dokumentmenge.
87. Prüfprotokolle werden als echte strukturierte Prüfdaten gespeichert; nicht nur als statische PDF-Datei.
88. Die jeweils verwendeten Daten werden als Dokument-Snapshot gespeichert.
89. Wiederholungsdruck verwendet den historischen Stand; fachlich geänderte Neuerzeugung erzeugt eine neue Revision.

Aktuell vorgemerkte Dokumentarten:

- Konformitätserklärung
- Prüfprotokoll Fertigung
- Prüfprotokoll Endkontrolle
- Laufkarte
- Bestellung/Übersicht Fehlteile
- Typenschild
- Prüfetikett / Infoschild
- Beipackzettel
- Blatt Versand
- Blatt Umbau
- Kommissionierungsdruck
- Ordneretiketten

## 7. Regel für neue hochgeladene Dokumente

Jede weitere vom Nutzer bereitgestellte Fertigungs-, Prüf-, Bescheinigungs- oder Druckvorlage wird in der vorgegebenen Reihenfolge analysiert.

Das Analyseergebnis muss mindestens enthalten:

- Originalbezeichnung/Dateiname
- fachlicher Zweck
- Prozessphase
- Ausgabeebene: Projekt / Verteilung / physischer Schrank
- automatisch vorzufüllende Felder
- manuell auszufüllende Felder
- Auswahlfelder und zulässige Werte
- Pflichtfelder
- Prüflogik / Plausibilitätsprüfung
- Unterschrift/Prüfer/Freigabe, sofern vorhanden
- Druckanzahl
- Druckreihenfolge
- Dateiformat
- Archivierungs- und Revisionsregel
- Verknüpfung zu Projekt, Auftrag, Verteiler und Schrank

Die Erkenntnisse werden dauerhaft im Repository unter `docs/` gesichert. Bereits analysierte Vorlagen werden bei späterer Entwicklung aus diesen Spezifikationen weiterverwendet; der fachliche Inhalt soll nicht erneut vom Nutzer abgefragt werden.

## 8. Technische Leitplanke

SAB-P ist die individuelle Oberfläche und Prozesssteuerung. Für stabile Kernprozesse werden die Odoo-Standardmodelle verwendet:

- Bestellung: `purchase.order` / `purchase.order.line`
- Wareneingang, Rückstand, Rücksendung und Lagerbewegung: `stock.picking` / `stock.move`
- Eingangsrechnung/Gutschrift: `account.move` / `account.move.line`

SAB-P hält zusätzlich die projekt-, verteiler- und schrankbezogene Zuordnung und zeigt die Odoo-Dokumente innerhalb der SAB-P Suite an.

Es darf dauerhaft keine zweite, widersprüchliche Wahrheit für Bestellung, Bestand oder Rechnung entstehen.

## 9. Bestätigter technischer Entwicklungsstand

### Odoo.sh-Basisstand 20.08.2026

Der zuletzt bestätigte Odoo.sh-Basisstand vor Erweiterung der Lieferantenrückgabe umfasst **138 Tests mit 0 Failures und 0 Errors**. Damit sind insbesondere folgende integrierte Standard-Odoo-Abläufe als gemeinsame Basis bestätigt:

- Erzeugung echter Odoo-Bestellungen aus SAB-P-Materialbedarfen,
- getrennte Bestellfreigabe und Rollenprüfung,
- Lieferanten-Auftragsbestätigung mit Abweichungsprüfung,
- vollständiger und teilweiser Wareneingang,
- Odoo-Backorder bei Teillieferungen,
- Erhalt der SAB-P-Projekt-/Bedarfs-/Schrankzuordnung im Backorder,
- Odoo-Kommissionierung und Lagerreservierung,
- Erzeugung und Buchung echter Lieferantenrechnungen,
- Drei-Wege-Abgleich Bestellung ↔ Wareneingang ↔ Eingangsrechnung einschließlich expliziter Abweichungsfreigabe.

Dieser grüne Stand ist die Referenzbasis für nachfolgende Erweiterungen. Neue Funktionen dürfen erst nach eigenem Odoo.sh-Build als build-bestätigt bezeichnet werden.

### Lieferantenrückgabe – aktueller nächster Schritt

Die Lieferantenrückgabe nach bereits gebuchtem Wareneingang ist implementiert und besitzt einen eigenen Regressionstest, ist aber noch **nicht Odoo.sh-buildbestätigt**.

Verbindlicher Sollablauf:

1. vollständiger Wareneingang wird gebucht,
2. Rückgabe wird über den echten Odoo-Return-Wizard `stock.return.picking` erzeugt,
3. die Rückgabebewegung behält Materialbedarf, Projekt, Beschaffungspaket und Schrankzuordnung,
4. die Rücksendung reduziert die effektive Odoo-Eingangsmenge,
5. SAB-P gibt die entsprechende Projektreservierung frei,
6. der Bedarf wechselt bei verbleibender Unterdeckung wieder auf `ordered` / `partial_received`,
7. der reale Fehlbestand wird wieder als Bestellbedarf sichtbar,
8. die Rücksendung wird als eigener nachvollziehbarer Lagerabgang protokolliert.

Referenztest: 6 Stück erhalten → 2 Stück an Lieferant zurück → 4 Stück effektiv erhalten → 2 Stück Fehlbestand.

### Verpackungseinheiten im operativen Lagerablauf – 10.12.2026

Ab `19.0.5.176.0` werden neue native Wareneingänge, Retouren und
Kommissionierungen unabhängig von der Bestell-Verpackungseinheit in der
Bedarfseinheit geführt. Auch Netto-EK und Projektzuordnungsliste verwenden
dieselbe Einheit. Der oben beschriebene Retourenfall ist zusätzlich mit einem
Sechserpack und mit teilgelieferten Meterrollen geprüft. Angebots- und
Technikreferenzen werden nicht geändert. Historische Fehlbuchungen werden nicht
automatisch repariert. Nachweise und Grenzen:
[Operative Lageranbindung](STOCK_UOM_BRIDGE_19.0.5.176.0.md).

### Nativer Historienabgleich als Planungsvoraussetzung – 10.12.2026

`19.0.5.177.0` ergänzt einen privaten lesenden Abgleich echter nativer
Bestellpositionshistorie. Teilzugänge, Retouren, stornierte Rückstände und offene
Ersatzbewegungen werden getrennt und in der Produktreferenzeinheit ermittelt;
fehlende Sichtbarkeit und widersprüchliche Mengen führen zur Ablehnung.
Der Abgleich ist mit neun echten Odoo-Regressionen und einem vollständigen
lokalen Modulupgrade geprüft. Er stellt noch keine gemeinsame operative
Mindestbestandsplanung dar: aktuelle Bedarfs-/Reservierungszuordnung und
gemeinsamer Transaktionsschutz müssen vor Aktivierung verbunden werden.
Siehe [Nativer Bestellpositionsabgleich](MINIMUM_STOCK_BOUND_RECEIPT_ADAPTER_19.0.5.177.0.md).

### 12.12.2026 – 19.0.5.178.52: Nativer Rechnungsbuchungseinstieg

Ausgang 178.51: 330 native Odoo-Tests, 5 PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich, separate Aggregationsdiagnose weiterhin 7 statt 3. Der vorhandene kumulative Drei-Wege-Abgleich läuft am nativen _post-Einstieg einschließlich fälliger automatischer Belege; Freigabemetadaten sind nicht direkt schreibbar. Zehn isolierte Kandidatenprüfungen erfolgreich, zwei native Regressionen ergänzt. Neue CI, Odoo.sh/GUI sowie Storno-/Entwurfsrücksetzpfade noch offen; keine historische Änderung und keine native Aggregation. [Nachweis](THREE_WAY_NATIVE_POST_19.0.5.178.52.md).

### 12.12.2026 – 19.0.5.178.53: Explizite neue NTG aus ungeklärtem Altentwurf

Ausgang 178.52: beide GitHub-Workflows success; 830/833 Python-Tests (3 übersprungen), 332 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich. Separate native Aggregationsdiagnose weiterhin 7 statt 3. Neue NTG aus älterer, noch ungeklärter, nicht versendeter und nicht preisgebundener Entwurfszeile übernimmt den hinterlegten Zuschlagsfaktor in Vorschau und beim expliziten Speichern. Gelöschte/stornierte Entwürfe mit registriertem NTG-Preis belegen ihre Nummer weiterhin; neue NTG akzeptiert keine bereits vergebene Nummer. Elf isolierte Prüfungen des Kandidaten bestanden; sieben scheitern auf dem Ausgangscode (darunter auch isolierte Rechte-/Aufrufgrenzen, kein Beweis eines nativen Sicherheitsverstoßes). Drei native Regressionen ergänzt; neue CI, Odoo.sh/GUI noch offen. Keine historische oder produktive Datenänderung; gebundene Entwurfszeilen bleiben gesperrt. Keine native Bestellaggregation. [Nachweis](NTG_PENDING_VERSION_19.0.5.178.53.md).


### 12.12.2026 – 19.0.5.178.54: Lieferantenidentität vor nativer Freigabe/Versand

Ausgang 178.53: beide GitHub-Workflows success; 841/844 isolierte Python-Prüfungen, 335 native Odoo-Tests, fünf PostgreSQL-Tests und beide Mindestbestandsproben erfolgreich. Separate Aggregationsdiagnose weiterhin 7 statt 3. Offene native SAB-P-Bestellungen mit Materialzuordnung prüfen unmittelbar vor Freigabe und offenem Versand/Druck den aktuellen Lieferantenkontakt, den gewählten gültigen Lieferantenartikel und genau eine passende Lieferantenartikelnummer im nativen Bestelltext. Elf isolierte Kandidatenprüfungen bestanden; zwei native Regressionen ergänzt. Keine automatische Korrektur historischer Belege; neue native CI, GUI/Odoo.sh und Stammdatenparalleltest offen. Keine native Aggregation. [Nachweis](NATIVE_PURCHASE_SOURCE_PREFLIGHT_19.0.5.178.54.md).


### 12.12.2026 – 19.0.5.178.55: explizite Lagerartikel im nativen Bestellentwurf

Neuer operativer Dialog für freie Lagerartikel mit tatsächlicher nativer Bestellung und Ledger-Spiegelung ausschließlich neuer gekennzeichneter direkter Zugänge/Retouren. 8 isolierte Kandidatenprüfungen erfolgreich, native End-to-End-Regression ergänzt; native CI und Odoo.sh/GUI noch offen. Keine vollständige Pflichtklassifizierung, keine Projektzusatz-/NTG- oder Aggregationsumsetzung. [Paketnachweis](NATIVE_FREE_STOCK_EXTRA_19.0.5.178.55.md).


### 13.12.2026 – 19.0.5.178.77: unabhängiger Wareneingangsabgleich auch bei gleicher Einheit

Ausgang 178.76 (`9eadb653c229a0b03e101a3fbaf4ff1969a70a2e`): GitHub-Schnelltests 49143155984 und Community 49143155976 success; 994/997 isolierte Python-Prüfungen (3 übersprungen), 347 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Die operative direkte Liefermengenerfassung prüft bei identischer Bestell- und Lagereinheit jetzt ebenfalls die tatsächlich abgeschlossenen zählenden Lagerbewegungen statt die gerundete Empfangsanzeige mit sich selbst abzugleichen. Falsche Artikel und nicht endliche/negative Bewegungsmengen werden abgewiesen. Neun lokale isolierte Methodenkörperprüfungen erfolgreich (Ausgang: neun fehlgeschlagene Assertions/Subtests). Native Regression mit echter Teil-/Restbuchung und Fehler-Injektion in den lesenden Bewegungsresolver erweitert; Kandidaten-CI, Odoo.sh und GUI offen. Keine historische oder produktive Datenänderung; keine operative Bestellaggregation. [Nachweis](NATIVE_RECEIPT_EXACT_HISTORY_19.0.5.178.77.md).

## 26.12.2026 – Original-LV und Fertigungsmonitor

Bei SAB-P LV-Angeboten ist das unveränderte Original-Leistungsverzeichnis optional direkt am Angebot zu speichern. Ohne Datei bleiben Kalkulation, Freigabe und Auftrag voll nutzbar. Die Datei wird nicht an Kunden übermittelt. Revisionen erhalten den ursprünglichen Dateistand unabhängig; freigegebene Angebote bleiben festgeschrieben.

**Letzter separater Entwicklungsschritt, erst nach fachlicher Gesamtumsetzung:** nächtliche KI-Auswertung der archivierten Original-LV-Texte gegen freigegebene Kalkulationsartikel-Zuordnungen. Bestätigte Zuordnungen und manuelle Korrekturen projektübergreifend lernbar machen; neue LV-Angebote mit Vorschlägen unterstützen, unklare Positionen ausdrücklich zur menschlichen Prüfung vorlegen. Keine KI-Verarbeitung, automatische Preis-/Artikeländerung oder externe Datenübermittlung in diesem Paket.

Fertigungsmonitor muss für Systemadministratoren direkt sichtbar sein; weitere interne Anzeigezugänge einzeln in der Mitarbeiterverwaltung freigeben oder entziehen. Kein pauschales Freischalten aller Mitarbeiter, keine zusätzlichen Projekt-/Lager-Schreibrechte. Details und Nachweis: [Original-LV und Monitorzugang](ORIGINAL_LV_MONITOR_ACCESS_19.0.5.178.356.md).

## 26.12.2026 – Einzelstücklisten technisch bearbeiten

Im bestätigten Schaltplanauftrag öffnet die Technik die Mengenmatrix direkt in Odoo. Die Vorlage ist das Blatt Bst01 mit je einer Spalte pro Verteiler. Links stehen Artikel, Gesamtmenge, Artikelnummer und Lieferant. Die Zeile am Ende durchsucht den Materialstamm. Mengenänderungen, neue Zuordnungen und bestätigte Entfernungen werden je Verteiler in den Entwurf geschrieben. Mehrere Ursprungspositionen in derselben Zelle bleiben getrennt bearbeitbar. Gesperrte Verteiler bleiben sichtbar.

Erst nach der Mengenbearbeitung prüft der Techniker die Abweichungen zur unveränderlichen Angebotsbasis einschließlich Material-EK je Änderung und Verteiler sowie in Summe. Fehlende Preise erfordern eine bewusste Bestätigung. Er gibt die ausgewählten Einzelstücklisten ausdrücklich frei. Die in der Mengenmatrix geprüfte und ausdrücklich freigegebene Auswahl wird im gleichen Vorgang automatisch zu einer Einkaufs-Gesamtstückliste zusammengefasst. Sie bleibt bis zur ausdrücklichen Übergabe in der Technik. Eine manuelle Zusammenfassung bleibt für andere Freigabewege und Altbestände möglich.

## 26.12.2026 – Einkauf und Lager

**Technik → Stücklistenübersicht** zeigt offene Stücklisten oben. Nach der technischen Kostenprüfung fasst das System die ausgewählten Verteiler zusammen. „Kosten prüfen und übergeben“ führt die berechtigte Person zur ausdrücklichen Einkaufsfreigabe. Erst danach erhält der Einkauf Zugriff. Die MA-Nummer bezeichnet eine Materialanforderung. „Materialmatrix als Excel“ steht bei aktiven Gesamtstücklisten zur Verfügung.

**Einkauf → Freigegebene Stücklisten** zeigt zu jeder MA die verknüpften Bestellungen. Der Einkauf prüft Artikel, Mengen, Lieferanten und die Abweichung vom Angebots- und Technik-EK. Es gibt zwei Wege.

1. „Direkt bestellen“ nutzt die bereits reservierte Menge. Bei 500 Stück Bedarf und 100 reservierten Stück beträgt der Vorschlag 400 Stück. Die 100 Stück liegen bis zur tatsächlichen Entnahme im Lager.
2. „Vorkommissionieren“ öffnet eine Lageraufgabe. Unter **Lager → Vorkommissionierung** bestätigt das Lager die tatsächliche Entnahme pro Projekt und Verteiler. Bei 90 gefundenen Stück bleiben 10 bis zur Nachzählung gesperrt. Bestätigt die Zählung den Fehlbestand, bietet „Fehlmengen bestellen“ 410 Stück an. Die Bestellvorbereitung ist während der aktiven Lageraufgabe gesperrt.

Im Kostenvergleich kann der Einkauf die Auffüllung des Mindestbestands je Artikel gesondert auswählen. „Bestellen“ erstellt Entwürfe je Lieferant. **Einkauf → Beschaffungs-Dashboard** enthält die verbindliche Versandaktion für einzelne oder mehrere Bestellungen. Die bestehenden Bestellfreigaberechte gelten weiter. Nur ein erfolgreicher Versand mit Zeitstempel öffnet den Wareneingang. Bei älteren Bestellungen ohne Versandnachweis muss der tatsächliche Versand vor einer Weiterbearbeitung geklärt werden. Keine automatische Nachsendung.

**Lager → Lagerartikel** zeigt dieselben Produkte und Bestände wie die Kalkulationsdatenbank. „Bestand zählen“ erfasst die gezählte Gesamtmenge am ausgewählten Lagerort für einfache lagergeführte Einzelartikel in Stück, Meter oder Kilogramm ohne Chargen oder Seriennummern. Die Kalkulationszeiten bleiben in der Kalkulationsdatenbank.

**Lager → Wareneingang** erfasst die gelieferten Mengen und den Lieferschein. Der Projektanteil bleibt Projekt und Verteiler zugeordnet. Lagerzusätze und Auffüllmengen erhöhen den freien Bestand. Offene Mengen bleiben für Folgelieferungen erhalten. Bei einem abgebrochenen Restvorgang kann das Lager unter „Fehlende Restwareneingänge“ die verbleibenden Positionen wieder bereitstellen. Die Bestellmenge ändert sich dadurch nicht. „Kommissionierung“ bucht bei der tatsächlichen Entnahme die zugehörige Reservierung und den Bestand gemeinsam aus.


### Lieferantendaten und Wareneingang ab Version 19.0.5.178.362

Unter **Einkauf → Lieferanten** oder über **Lieferantendaten** an der Bestellung pflegt der Einkauf Anschrift, Telefon, Bestell-E-Mail und Zahlungsbedingung am verknüpften Odoo-Kontakt. Für Kontakte mit weiteren Rollen und für Bankdaten gelten die Odoo-Kontaktrechte. Der Kontakt ist über den Kontakt-/Adressstamm am Lieferanten erreichbar. Neue Bestellungen übernehmen das Zahlungsziel. Bei einem offenen Entwurf kann es ausdrücklich übernommen werden. Freigegebene Bestellungen bleiben unverändert.

Vor „Bestellen“ prüft die Suite Name, Straße, PLZ, Ort, Land, Zahlungsbedingung und eine eindeutige Empfängeradresse. Bei fehlenden Angaben öffnet sich die Korrektur. Die gesamte Auswahl bleibt unversendet. Nach dem Speichern erneut prüfen und „Bestellen“ wählen.

Auf dem Entwicklungszweig verwendet der Bestellversand ausschließlich den unter **Einstellungen → Testadresse für Bestellungen** eingetragenen Empfänger. Die Adresse gehört in die Entwicklungsdatenbank. Nach Neuaufbau mit leerer Datenbank muss die Einstellung neu gesetzt werden. Bei fehlender Testadresse ist der Versand gesperrt. Die Umleitung gilt ausschließlich für die SAB-P-Bestellaktion.

**Lager → Wareneingang** öffnet per Zeilenklick die Sammelerfassung. Gleiche Artikel einer Bestellung mit gleicher Einheit und gleichen Konditionen erscheinen zusammen. Die Zeile zeigt die Verteilung der eingegebenen Menge. Für eine andere Verteilung zwischen Bestellzeilen „Einzelpositionen anzeigen“ wählen. „Details“ zeigt die einzelnen Bewegungen. Seriennummern, komplexe Lagerwege oder bereits erfasste Belege erfordern die Detailansicht.

### Kommissionierlisten und Bestellung ab Version 19.0.5.178.364

**Lager → Kommissionierung** zeigt offene Positionen einschließlich Restmengen. Der Filter „Unbearbeitet“ grenzt auf Positionen ohne bisherige Entnahme ein. Die Vorkommissionierung bleibt ein eigener Vorgang.

1. Einzelne Positionen markieren und „Liste für Markierung erstellen“ wählen. Für ganze Projekte oder mehrere Verteiler „Projekte / Verteiler auswählen“ öffnen. Ohne Eingrenzung übernimmt „Alle offenen Positionen“ nach Bestätigung sämtliche freien offenen Positionen der aktuellen Firma. Dabei gelten keine Filter aus der vorherigen Ansicht.
2. Die nummerierte Liste ist unter „Kommissionierlisten“ wieder auffindbar. Solange sie aktiv ist, sind ihre Positionen für andere Listen gesperrt. „Liste verwerfen“ gibt sie ohne Lagerbewegung frei. Alte Ausdrucke dann vernichten.
3. „Kommissionierliste drucken“ erzeugt die Druckanforderung für ein A4-PDF mit getrennten Projekten und Verteilern. Die Suite kann den Papierauswurf am Drucker nicht bestätigen. Bei Bedarf „Erneut drucken“ wählen.
4. Material entnehmen, tatsächliche Mengen prüfen und Abweichungen unter „Ist“ eintragen. 0 bedeutet keine Entnahme. „Entnahmen gemeinsam buchen“ mit der geprüften Auswahl bestätigen. Die Lagerbelege bleiben je Beschaffungspaket und Lager getrennt. Jede Bewegung gehört zu ihrer ursprünglichen Projektposition. Ein Fehler stoppt die gesamte Buchung. Restmengen stehen anschließend wieder zur Auswahl.

**Einkauf → Freigegebene Stücklisten → Bearbeiten → Bestellung vorbereiten** funktioniert auch ohne reservierbaren Bestand. In der Auftragsmatrix öffnet „Offene Bestellpositionen → Bestellung vorbereiten“ die markierten Positionen oder ohne Markierung alle offenen Positionen der gefilterten Auftragsliste. Fehlende Lieferanten zuerst zuordnen und „Übernehmen und Kosten prüfen“ wählen. Der Kostenvergleich umfasst die ursprüngliche Auswahl. Beim erstmaligen Zuordnen eines Lieferanten zu einem unveränderten Artikel darf bereits ein Fertigungsauftrag bestehen. Die Sperre für technische Änderungen bleibt bestehen.

„Bestellen“ im Kostenvergleich erstellt Entwürfe je Lieferant. „Bestellungen zum Auftrag“ zeigt verknüpfte Bestellungen. Freigabe und Versand erfolgen gesondert unter **Einkauf → Beschaffungs-Dashboard**. Ein Fertigungsauftrag löst keine Lieferantenbestellung aus.

### Artikelzeilen in der technischen Matrix ab Version 19.0.5.178.365

Unter **Einzelstücklisten – technisch bearbeiten** entfernt der Papierkorb links am Artikel alle Zuordnungen dieser Zeile in den angezeigten Verteilern. Der gebogene Pfeil stellt die Mengen vor dem Entfernen wieder her. Eine einzelne Menge lässt sich mit 0 oder einem leeren Feld entfernen. Solange noch eine Menge übrig ist, bleibt die Zeile sichtbar.

„Entwurf speichern“ oder „Änderungen und Kosten prüfen“ übernimmt die Änderungen nach Bestätigung. Neue Zeilen ohne Menge entfallen automatisch. Bei einem Schloss ist mindestens eine Zuordnung geschützt. Dann lassen sich nur einzelne Mengen in den offenen Entwürfen ändern. Artikelstamm und ursprüngliches Angebot bleiben erhalten.

### Technik und Einkauf ab Version 19.0.5.178.365

**Technik → Stücklistenübersicht** und **Auftrag → Stücklisten öffnen** führen bei den neuen Einzel- und Gesamtstücklisten zur Materialmatrix. Sie zeigt Artikel, Artikelnummer, Einheit, Gesamtmenge und die Mengen je Verteiler. Entfallene Angebotspositionen bleiben in der Kostenhistorie. Die aktuelle Materialliste zeigt nur tatsächlichen Bedarf. „Details“ öffnet die vollständige Ansicht. Die Kostenprüfung zur Freigabe und die vollständigen Druck- und Excel-Ausgaben bleiben erhalten.

**Einkauf → Freigegebene Stücklisten → Bearbeiten** öffnet die Bearbeitungsmatrix mit Preisen. Weitere Angaben und Kostenvergleiche stehen unter „Details“.

**Einkauf → Beschaffungs-Dashboard → Bestellen** öffnet für eine oder mehrere Bestellungen eine Auswahl. Das Öffnen und Abbrechen lösen keine Freigabe und keinen Versand aus.

- „Manuell freigeben“ gibt die ausgewählten Entwürfe intern frei. Es gibt keinen Versandnachweis. Die Bestellung ist unter „Freigegeben, Versand offen“ zu finden. Wareneingang und automatische Liefererinnerungen bleiben bis zum bestätigten Versand gesperrt.
- „Per E-Mail bestellen“ zeigt die Empfänger und erfordert eine Bestätigung. Für offene Entwürfe sind zusätzlich Freigaberechte erforderlich. Jede Bestellung geht mit ihrem PDF einzeln in die Warteschlange. Im Entwicklungsbetrieb gilt die konfigurierte Testadresse. Erst der erfolgreiche Versand setzt das Versanddatum.
- Wer ausschließlich Einkaufsrechte hat, kann bereits intern freigegebene Bestellungen versenden. Wer ausschließlich freigeben darf, erhält keine Versandfunktion.

### Technische Korrektur und Übergabe ab Version 19.0.5.178.366

Bei neuen Schaltplanaufträgen führt „Einzelstücklisten technisch bearbeiten“ direkt zur Mengenmatrix. Nach „Änderungen und Kosten prüfen“ die Verteiler markieren und die Auswahl technisch freigeben. Die Matrix bietet Berechtigten die gerade gebildete Gesamtstückliste zur Übergabe an. Mit „Später“ bleibt die Übergabe offen. Aus der vollständigen Matrix lässt sich dieselbe Gesamtstückliste über ihre MA-Nummer erneut aufrufen. Bei getrennten Rollen übernimmt der Freigeber unter **Technik → Stücklistenübersicht**. Erst die bestätigte Übergabe erzeugt den Einkaufsbedarf. Eine Bestellung wird dabei weder angelegt noch verschickt.

Vor der Übergabe kann die Projektleitung das Schloss am Artikel oder Verteiler antippen und die Rückfrage bestätigen. Die Korrektur gilt für einen Verteiler. Beim Abbrechen bleibt der bisherige Stand bestehen. Nach der Prüfung übernimmt die erneute technische Freigabe die Korrektur gemeinsam in Einzel- und Gesamtstückliste. Die MA-Nummer, das ursprüngliche Angebot, der erste Technikstand und die übrigen Verteiler bleiben erhalten. Bei bereits angelaufener Fertigung oder Beschaffung ist eine direkte Korrektur gesperrt. Der Einkauf muss nach einer Änderung den aktuellen Stand prüfen.

Die Materialmatrix nutzt die Formularbreite. Bei vielen Verteilern lässt sich die Tabelle seitlich verschieben. Die Artikelspalten folgen dem hellen oder dunklen Farbschema.

### Wareneingang und Kommissionierung ab Version 19.0.5.178.366

Im **Wareneingang aus der Bestellung** zeigt der Reiter „Artikel“ bei mehrfachen Positionen je Produktvariante und Einheit den Gesamtbedarf und die Liefermenge. „Liefermengen erfassen“ öffnet die Erfassung des Lieferscheins und der Teilmengen. „Einzelpositionen anzeigen“ führt zur ursprünglichen Verteilung. Projekt und Verteiler bleiben auch bei Teillieferungen zugeordnet.

Unter **Lager → Kommissionierung** prüft die Liste vor der Buchung die Summe aller ausgewählten Ist-Mengen pro Artikel am Entnahmelagerort. Die Projektreservierung in der Suite allein garantiert keinen freien Odoo-Bestand. Ein Hinweis nennt benötigte, freie und fehlende Mengen sowie sichtbare reservierende Lagerbelege. Bei einer Abweichung die Reservierungen und den Lagerplatz prüfen. Nach dem Druck die tatsächlich entnommene Menge je Verteiler unter „Ist“ eintragen. 0 bedeutet keine Entnahme. „Entnahmen gemeinsam buchen“ prüft erneut und bucht die Auswahl gemeinsam. Bei einem Fehler bleibt die gesamte Liste offen. Nach einer Teilbuchung lassen sich Restmengen später auswählen.

Bei neuen Schaltplan-Projektaufträgen laufen direkte Materialartikel im Verteiler über die Stückliste und die Entnahme. Beim Bestätigen des Auftrags entsteht dafür keine zusätzliche Kundenlieferung. Reguläre Verkaufszeilen behalten ihre Lieferungen. Bestehende Lagerbelege werden nicht automatisch storniert oder entsperrt.

### Einkaufsmatrix ab Version 19.0.5.178.368

Unter **Einkauf → Beschaffungs-Dashboard** stehen offene Stücklisten über den Bestellungen. Über **Einkauf → Freigegebene Stücklisten** erreicht der Einkauf auch bereits bearbeitete Listen. „Bearbeiten“ öffnet für übergebene Verteiler die gleiche Matrix wie in der Technik. Eine Übergabe alleine markiert die Liste noch nicht als vom Einkauf geöffnet.

Der Einkauf sieht zusätzlich den kalkulierten und den aktuellen Netto-EK je Einheit sowie die aktuellen Kosten der Artikelzeile. Bei verschiedenen Einkaufspreisen steht der jeweilige Preis bei der Verteilermenge. Der kalkulierte Preis je Einheit ist bei mehreren Angebotspreisen der mengengewichtete Mittelwert. Ein Strich kennzeichnet einen fehlenden Vergleichswert.

1. Das Schloss am Verteiler oder Artikel kurz gedrückt halten. Bei mehreren möglichen Verteilern einen auswählen.
2. Mengen und Netto-EK ändern. Über den Stift beim Lieferanten lässt sich die Zuordnung bearbeiten. Papierkorb oder Menge 0 entfernt die Zuordnung im ausgewählten Verteiler.
3. Über „Zeile hinzufügen“ nach Artikel oder Nummer suchen. Für Zusatzmaterial Menge und Verwendung wählen. Interne Mehrkosten bleiben im Projekt. Ein Nachtrag durchläuft die gesonderte Nachtragsprüfung.
4. Über „Änderungen und Kosten prüfen“ die Änderungen und Abweichungen prüfen, begründen und mit „Kosten freigeben“ bestätigen. Damit werden die Einzelstückliste des gewählten Verteilers, die Gesamtstückliste und der zugehörige Bedarf gemeinsam aktualisiert. Angebot, erster Technikstand und andere Verteiler bleiben unverändert.
5. Die Matrix sperrt sich wieder. Bereits gebundene Positionen bleiben geschützt. „Bestellung vorbereiten“ startet die gesonderte Bestellprüfung. Die Kostenfreigabe selbst legt keine Bestellung an und versendet keine E-Mail.


### Bestellübersicht – Statusreiter (.371)
Unter Einkauf → Beschaffungs-Dashboard: Über die Reiter Alle Bestellungen, Offene Vorgänge, Bestellvorschläge, Noch nicht geliefert, Teillieferungen, Vollständig geliefert und Storniert zwischen den Bestellzuständen wechseln. Der obere Arbeitsvorrat ist davon unabhängig. Weitere Suchfilter bleiben bestehen; „Alle“ entfernt nur die Bestellstatusfilter. Die Spalte Bestell- und Lieferstatus ist sortier-, such- und gruppierbar; das Bestelldatum ist standardmäßig sichtbar. Keine Änderung der Bestellfreigabe oder Lagerbuchung.

### Lager und Sammelkommissionierung ab Version 19.0.5.178.378

Unter **Lager → Lagerartikel** bleiben Platz und Arbeitszeiten in der Liste ausgeblendet. Die Artikelzeile öffnet die vollständige Produktkarte aus der Kalkulation. Die Lagerrolle kann dort den Fixpreis oder über **Lieferantenartikel → Preise bearbeiten** den Listenpreis, Einkaufspreis und Rabatt pflegen.

Bei **Lager → Wareneingang** fasst die Artikelübersicht gleiche Produktvarianten mit derselben Einheit je Eingang zusammen. Auch bei einem begonnenen Lieferschein bleiben Summen sichtbar. Wenn der Wareneingang eine getrennte Erfassung erfordert, führt **Einzelpositionen anzeigen** zu den Bewegungen. Im Reiter **Artikelübersicht** können die Summen während der Eingabe kontrolliert werden. Der Reiterwechsel löst keine Buchung aus.

Unter **Lager → Kommissionierung** steht die Projektreservierung in der Spalte **Für Entnahme reserviert**. Die Kommissionierliste prüft je Artikel und Entnahmelager den freien Bestand über alle ausgewählten Projekte hinweg. Bei einer gemeinsamen Fehlmenge sind alle beteiligten Positionen markiert. Das Lager entscheidet, welcher Verteiler welche Menge erhält.

Auf dem ersten Ausdruck sind die Ist-Felder zum handschriftlichen Eintragen frei. Änderungen unter **Ist** erscheinen beim erneuten Druck neben dem ursprünglichen Plan. Auch eine Korrektur auf null wird gedruckt. Der ausgewiesene Rest berücksichtigt die Korrektur. Erst **Entnahmen gemeinsam buchen** bucht das Material aus und lässt den Rest je Projekt und Verteiler offen.

### Preisänderung über die Lagerartikel ab Version 19.0.5.178.379

**Lager → Lagerartikel** öffnet über die Artikelzeile dieselbe Karte wie die Kalkulation. Unter **Lieferantenartikel → Preise bearbeiten** zeigt der Dialog den Netto-EK nach Rabatt bereits während der Eingabe. Bei einem EK von 12,00 und 10 % Rabatt ergibt sich 10,80. Der Listenpreis bleibt ein eigener Wert. Erst **Preis speichern** übernimmt die Änderung.

Wenn sich der Preis oder die Preisquelle während der Bearbeitung geändert hat, bleibt der neuere Stand erhalten. Den alten Dialog schließen und den Preis am Artikel erneut öffnen. Die Prüfung umfasst auch den Fixpreis.

Die sieben internen Modelle für Buchungssperren, Versandnachweise, Mindestbestandsplanung und Materialzuordnung haben ausdrückliche ACL-Einträge ohne Lese-, Schreib-, Anlage- und Löschrechte. Die internen Abläufe greifen weiter über ihre Fachaktionen zu. Odoo addiert gewährte Rechte. Weitere ACLs mit positiven Rechten würden den direkten Zugriff ermöglichen und sind deshalb für diese Modelle im Test ausgeschlossen.


### 26.12.2026 – Liefertermin bei freier Bestellung (19.0.5.178.380)

Im Bestellentwurf über **Artikel ergänzen** kann jetzt der gewünschte Liefertermin je Artikelposition direkt gewählt werden. Ohne Eingabe gilt unverändert die Lieferzeit des Lieferantenartikels. Bei ausdrücklich gewähltem Termin dürfen Lagerpositionen nur mit exakt übereinstimmendem Lieferzeitpunkt zusammengefasst werden. Auch der nachträglich zugeordnete Projektmehrbedarf übernimmt den ausgewählten Termin. Keine Änderung bestätigter Bestellungen oder Lagerbuchungen.


### 26.12.2026 – Bestelldashboard: Verwendung und Positionsfortschritt (19.0.5.178.381)

Projektmaterial, freier Lagerbedarf und gemischte Bestellungen sind aus den realen Materialzuordnungen filter- und sortierbar. Fehlende/unklare Zuordnungen bleiben als Prüfstatus sichtbar. Anzahl der Artikelpositionen, exakt vollständig gelieferte und offene Positionen getrennt; keine Mengenaddition über verschiedene Einheiten. Bestell- und Liefertermin sind als Datumsfilter verfügbar. Der obere Arbeitsvorrat und alle bestehenden Buchungs-/Rechtepfade bleiben unverändert. Kein Nachweis der Enterprise-GUI; siehe aktuelle kompakte Benutzerabnahme.


### 26.12.2026 – Ist-Kosten je Verteiler (19.0.5.178.382)

Im Fertigungsauftrag stehen tatsächlicher nativer Materialwert und SAB-P-Journalwert getrennt, Umfang der Kommissionierung, gebuchte Zeit und Lohnkosten sowie offene Zeitbuchungen. Direkt zu den zugeordneten Zeitbuchungen navigieren. Keine vollständige Herstellkostenfreigabe, keine Einlagerung oder Finanzbuchung. Siehe kompakte Benutzerabnahme.


### Einkaufsarbeitsvorrat – direkter Einstieg (.383)

Jede sichtbare Bestellnummer ist direkt anklickbar; mehrere Bestellungen lassen sich gemeinsam öffnen. Klick auf die Zahl ungedeckter Pflichtpositionen öffnet den bestehenden Einkaufsarbeitsbereich auf den tatsächlich ungedeckten Bedarf eingeschränkt. Bestehende Matrix, Disposition und Buchung bleiben unverändert. [Nachweis](ORDER_WORKLIST_DRILLDOWN_19.0.5.178.383.md).

### Technische Korrektur nach Übergabe ab 19.0.5.178.393

In der Mengenmatrix das Schloss am betroffenen Verteiler antippen oder gedrückt halten. „Zur Korrektur öffnen“ bestätigen, Material oder Mengen anpassen, „Korrektur prüfen“ wählen und „Korrektur technisch freigeben“. Erst die Bestätigung aktualisiert Einzelstückliste, Gesamtstückliste und bei bereits erfolgter Übergabe den offenen Bedarf mit seinen Reservierungen. Andere Verteiler und die ursprünglichen Vergleichskosten bleiben erhalten. Es entsteht keine Bestellung.

Reines Öffnen im Einkauf sperrt die Technik noch nicht. Sobald der Einkauf die Gesamtstückliste geändert hat, eine Bestellung vorbereitet wurde oder die Kommissionierung bzw. Fertigung begonnen hat, bleibt die technische Korrektur gesperrt. Das gilt auch für ältere Revisionen, wenn die Herkunft einer Bearbeitung unklar ist. Bei paralleler Arbeit die zuvor geöffnete Matrix neu laden.

### Einkauf und technische Nachträge ab 19.0.5.178.394

**Einkauf.** Im Bestelldashboard bei der Stückliste „Bearbeiten“ wählen und das Schloss am gewünschten Verteiler gedrückt halten. Mengen oder Einzelpreise korrigieren, „Änderungen und Kosten prüfen“ wählen, den Grund eintragen und die Kosten freigeben. Die Vorschau nennt die betroffenen Bestellnummern. Bereits zugeordnete Entwurfspositionen werden unter derselben Bestellnummer aktualisiert. Gleichartige Anteile bleiben bei gleichen Konditionen zusammengefasst. Für zusätzliche Artikel ohne Bestellzuordnung weiter „Bestellung vorbereiten“ nutzen. Die Kostenfreigabe löst keine Bestellung aus.

Eine manuell ausgelöste oder versendete Bestellung, eine angelaufene Kommissionierung und gebuchte Bewegungen schützen die betroffenen Positionen. Nachtragsmaterial kann der Einkauf bis zur Übernahme in die Angebotskalkulation anpassen. Entfällt der letzte offene Nachtrag, weist die Suite den Einkauf und den Vertrieb auf den leeren Angebotsentwurf hin. Der Vertrieb prüft und storniert ihn vor der Abrechnung.

**Vertrieb.** Im Angebotsentwurf unter „Technische Nachträge“ führt „Kalkulationsartikel suchen“ in den gesamten nicht archivierten Katalog. Die Suche berücksichtigt Bezeichnung, Kalkulationsnummer, Artikelnummer, Angebotstext und Suchbegriffe. „Nur verknüpfte Artikel“ zeigt die bisherigen Materialtreffer. Bei eindeutiger Übereinstimmung die Kalkulation prüfen und als NTG übernehmen. Andernfalls dienen Text und Gesamtzeit der gewählten Vorlage als Vorschläge je Materialeinheit. Bei Baugruppen die Minuten je Einheit prüfen. Die ursprüngliche Vorlage bleibt erhalten.

„Manuell nachkalkulieren“ öffnet dieselbe Eingabe ohne Vorlage. Minuten größer null reichen für die Vorschau aus. Bei null Minuten „Ohne Arbeitszeit kalkulieren“ ausdrücklich bestätigen. „In Kalkulation übernehmen“ legt einmalig einen neuen Kalkulationsartikel mit dem tatsächlichen Einkaufsprodukt an und fügt die Position im zugeordneten Verteiler des Nachtragsentwurfs ein. Menge, Netto-EK und Verteiler stammen aus der Einkaufsposition. Der ursprüngliche Kundenauftrag bleibt erhalten.

### Aktualisiertes Angebot mit technischen Nachträgen ab 19.0.5.178.396

Im Auftrag unter „Technische Nachträge“ die vorhandene Angebotsrevision öffnen. Je zusätzliche Position den passenden Kalkulationsartikel wählen oder manuell kalkulieren und in den zugeordneten Verteiler übernehmen. Dann oben „Angebot versenden“ wählen, das Gesamtangebot als PDF prüfen und mit „E-Mail senden“ in den Postausgang legen. Der Versand setzt weder einen Beauftragungsnachweis noch eine Abrechnungsfreigabe voraus.

Das PDF zeigt die ursprünglichen Positionen und die neuen NTG dieser Revision. Der Nachtragsaufschlag bleibt in den Preisen enthalten. Der separat angezeigte Anteil der neuen NTG ist bereits in der Summe berücksichtigt. Bei mehr als 480 Minuten je Einheit erscheint ein Prüfhinweis. Vor dokumentierter Beauftragung lässt sich die Zeit unter „Technische Nachträge“ mit „Arbeitszeit korrigieren“ ändern. Die Preisvorschau vor der Übernahme prüfen.

Der Versand verwendet die bestehende Revision und erzeugt keine neue Stückliste, keinen Auftrag, keine Bestellung und keine Rechnung. Eine offene Sendung sperrt den wiederholten Versand. Ändert sich nach dem Öffnen des Versanddialogs das Angebot oder die Zieladresse, den Versand neu vorbereiten. Außerhalb der Produktion gilt ausschließlich die konfigurierte Testadresse für Bestellungen. Fehlt diese, bleibt der Versand gesperrt.

Die spätere kaufmännische Entscheidung findet am Hauptauftrag unter „Beauftragung und Abrechnung“ über „Kaufmännisch prüfen“ statt. Vorhandene Rechnungsentwürfe und gebuchte Belege bleiben beim Angebotsversand unverändert.

### Lieferschein je fertigem Verteiler und Schlussrechnung ab 19.0.5.178.397

Sobald die Fertigung einen Verteiler fertig gemeldet hat, kann die Projektleitung mit Lagerrechten den Lieferschein vorbereiten. Im Fertigungsauftrag „Lieferschein für Verteiler vorbereiten“ wählen. Für mehrere Verteiler im Hauptauftrag oder im aktualisierten Nachtragsangebot „Lieferschein erstellen“ öffnen. Die Revision verwendet dabei den bestehenden Auftrag und dessen Einzelstücklisten. Der Versand eines Angebots gilt nicht als Beauftragung.

1. Fertigprodukt prüfen und die Liefermenge nur bei den gewünschten Verteilern eintragen. 0 lässt die Zeile aus. Das bereits zur Fertigung eingelagerte Produkt wird übernommen. Fehlt es, im Fertigungsauftrag „Fertigprodukt einlagern“ prüfen und die Verteiler neu laden.
2. „Freigeben und Lieferschein erstellen“ bestätigt die Fertigstellung des gesamten beauftragten Umfangs der ausgewählten Verteiler. In den Entwurf kommt nur die eingegebene Menge. Bei schon freigegebenen Verteilern reicht „Lieferentwurf erstellen“. Unfertige Verteiler bleiben offen.
3. Im Entwurf drucken und „Fertigprodukte reservieren“ wählen. Erst „Auslieferung buchen“ bestätigt den tatsächlichen Warenausgang.
4. Bei Nachträgen die Beauftragung am Hauptauftrag unter „Beauftragung und Abrechnung“ dokumentieren. Wenn alle Verteiler vollständig geliefert sind, mit Rechnungsrechten im gebuchten Lieferschein „Schlussrechnung vorbereiten“ wählen. Die gemeinsame Rechnung berücksichtigt den Hauptauftrag und die beauftragten Nachträge einschließlich Aufschlag sowie bereits abgerechnete Beträge. Entwurf prüfen und gesondert buchen.

Offene Lieferungen oder Rücknahmen und fehlende Restmengen sperren die gemeinsame Schlussrechnung bei laufender Auslieferung auch vor der Buchung. Ein erneuter Aufruf öffnet den vorhandenen Beleg. Für die technische Kalkulation und den Angebotsversand ist weiterhin keine Rechnungsfunktion erforderlich.

### Fertigungsauftrag bei technischer Freigabe ab 19.0.5.178.398

Bei der technischen Freigabe in der Matrix oder in der Einzelprüfung plant die Suite für jeden ausgewählten Verteiler genau einen Fertigungsauftrag mit acht Arbeitsschritten ein. Die Projektleitung findet ihn unter „Technik → Fertigungsaufträge“. Entwürfe und die Gesamtstückliste erhalten keinen eigenen Auftrag. Der Status „Geplant“ löst weder einen Arbeitsbeginn noch eine Bestellung aus.

Für früher freigegebene Verteiler öffnet die Projektleitung den bestätigten Hauptauftrag und wählt „Fehlende Fertigungsaufträge anlegen“. Die Schaltfläche erscheint bei fehlenden Aufträgen. Nach Bestätigung öffnet sich die Liste der zugehörigen Fertigungsaufträge. Die Funktion behält vorhandene Aufträge bei und reaktiviert keine Stornierungen. Es erfolgt keine rückwirkende Sammeländerung.

Ein automatisch eingeplanter Auftrag ohne begonnene Arbeit oder Folgebelege lässt die bisherigen Korrekturmöglichkeiten der Technik und des Einkaufs bestehen. Sobald die Arbeit am Verteiler begonnen hat, ist eine Änderung über die Matrix gesperrt. Die Fertigmeldung bleibt Voraussetzung für den Lieferschein.


### Herstellkosten bei Einlagerung ab 19.0.5.178.399

Im Dialog „Fertigprodukt einlagern“ werden belegte Materialentnahmen und gebuchte Lohnkosten automatisch zusammengefasst. Nur zusätzlich belegtes, noch nicht enthaltenes Hilfsmaterial und übrige Herstellkosten getrennt eingeben und begründen. Auch null Zusatzkosten ausdrücklich prüfen und bestätigen. Der berechnete Gesamtwert wird vor der Buchung gegen die aktuellen Direktkosten geprüft; bei Änderungen „Gebuchte Kosten aktualisieren“ wählen und erneut bestätigen. Die Einlagerung speichert die Kostenaufteilung unveränderlich. Die Verteilerauswertung zeigt sie separat; historische Einlagerungen ohne Aufteilung bleiben ungeklärt. Keine erneute Entnahme von Bauteilen.


### Originalmappen als Sammeldownload (.400)

Fertigung → Fertigungsauftrag → Originalmappen aller Schränke (ZIP). Zuerst vollständige Fertigungsdokumente vorbereiten. Für jede physische Instanz entsteht eine separate ZIP mit den fünf Originaldateien und Druckhinweisen; die Einzelausgabe bleibt verfügbar. Keine automatische Prüfungsfreigabe, kein Druck und keine Makroausführung.

### Angebotszeilen in der SAB-P Kalkulation (.402)

„Schaltschrank erstellen“ öffnet eine Kopfzeile mit LV-Position und Schaltschrankname. Die Spalte „Kalkulationsartikel“ enthält in den Positionen darunter die Artikelbezeichnung. Lange Namen brechen um. Zum Suchen auf den Artikel tippen. Mit dem Haken unter „NTG“ eine zulässige Position als Nachtrag markieren. „Wählen“ unter „LV / NTG“ öffnet die Positionsauswahl.

Die Spalte „VK gesamt“ zeigt in jeder Zeile den zugehörigen Positions-, Bauteil- oder Schaltschrankwert. Der individuelle Kundentext bleibt gespeichert und im Angebotsdruck erhalten. Bei Bedarf rechts über die Spaltenauswahl „Angebotstext“ und „Bemerkung“ einblenden.

### Freie Positionen und Materialänderungen (.403)

Unter „SAB-P Kalkulation“ mit „Freie Position“ Text, Menge, Netto-EK, Minuten und Platzeinheiten erfassen. Standard nutzt die Angebotskalkulation. Bei H1 bis H6 genau einen Faktor wählen. Dann gilt EK mal Faktor, ohne weitere Zuschläge oder Arbeitskosten. Zeit und Platz bleiben für die Auswertung erhalten. Die freie Position erzeugt keinen Artikelstamm und keinen automatischen Materialbedarf.

Technik und Einkauf prüfen vor der Freigabe den geänderten Materialwert. Neue Artikel je Verteiler intern übernehmen oder als NTG weiterkalkulieren. Bei Mehrmengen mit eindeutiger Zuordnung kann der Benutzer die Menge im Angebotsentwurf zum bisherigen Einheitspreis erhöhen. Nur die zusätzliche Menge geht ein, ohne neuen NTG-Aufschlag. Bei unklarer Zuordnung die Kalkulationsposition prüfen. Die Freigabe löst keinen Versand aus.

Ergänztes Projektmaterial auch bei interner Kostenübernahme beschaffen. Verfügbares Material reservieren, beim Kommissionieren entnehmen und nur den ungedeckten Rest in den Bestellentwurf übernehmen. Bei älteren Vorgängen über Bestelldashboard → Bearbeiten → Bestellung vorbereiten den Restbedarf erneut prüfen. Bereits ausgelöste Bestellungen bleiben erhalten. Bei Plan 0 ist die Ist-Menge bis zur offenen Menge eintragbar. Bei der Buchung werden Bestand und fremde Reservierungen geprüft.

### Fertigungsmonitor (.403)

Projektleitung, Administratoren und Mitglieder von „SAB-P Fertigungsleitung – Monitor verwalten“ können Projekt oder Verteiler markieren und nach Rückfrage „Ausblenden“ wählen. Die Projektauswahl umfasst auch die übrigen Seiten der aktuellen Ansicht. Die Auswahl gilt für die aktive Firma. Zurückholen über „Ausgeblendet“ → Auswahl → „Einblenden“. Projekt, Stückliste, Bestand und Fertigungsstatus bleiben dabei erhalten.

„Fertig melden“ erscheint einzeln an eindeutig zugeordneten, bearbeitbaren Fertigungsaufträgen. Dafür zuerst die Mehrfachauswahl aufheben. Die regulären Prüfungen des Fertigungsauftrags gelten weiter. Bis zur bestätigten Auslieferungsfreigabe bleibt der Verteiler im Monitor sichtbar, sofern ihn die Leitung nicht ausblendet. Die reine Monitorrolle hat nur Leserechte.

### Stücklistenübersicht (.404)

„Technik → Stücklistenübersicht“ und „Stücklisten öffnen“ im aktuellen Einzelstücklistenablauf starten mit dem Filter „Kompakt“. Die Zahl neben „Gesamtstückliste“ gibt die Anzahl der enthaltenen Verteiler an. Mit dem Pfeil aufklappen, die gewünschte Einzelstückliste antippen oder mit demselben Pfeil wieder schließen. Über die MA-Nummer die Gesamtstückliste öffnen. Noch nicht zusammengefasste Verteiler bleiben direkt sichtbar. Für die flache Liste den Filter „Kompakt“ entfernen.

### Materialverwendung pro Verteiler und Tastaturbedienung (.405)

In der technischen Matrix bei einem zusätzlichen Artikel zuerst die Menge beim jeweiligen Verteiler eintragen. Im selben Feld „Intern“ oder „Nachtrag“ auswählen. Die Zuordnung wird je Einzelstücklistenposition mit dem Entwurf gespeichert und bei der Kostenprüfung vorgeschlagen. Die endgültige Entscheidung fällt mit der Freigabe. Bereits kalkulierte Mehrmengen werden weiterhin zum bisherigen Preis ohne Nachtragsaufschlag geprüft. Die Verwendung eines Artikels ändert den physischen Materialbedarf nicht.

Im Einkauf muss sich ein Verteiler für zulässige Ergänzungen auch dann öffnen lassen, wenn bestehende Positionen gesperrt sind. Ausgelöste Bestellungen und gebuchte Bewegungen bleiben geschützt.

In der Angebotskalkulation den gefundenen Kalkulationsartikel mit Enter oder Tab übernehmen und die markierte Menge direkt überschreiben.

### Liefertermine und Fertigungsstand je Verteiler (.409)

Im Projekt unter „Angebotsdaten“ den voraussichtlichen Liefertermin setzen. Der benachbarte Reiter „Liefertermine“ zeigt die Verteiler der bestätigten Aufträge, vor der ersten Beauftragung die des jüngsten offenen Angebots. Ein interner Nachtrag erzeugt keinen zweiten Verteiler. Bei unterschiedlichen Terminen erscheint die Übersicht auch im betreffenden Angebot und in seiner technischen Nachtragsfassung.

Unter „Technik → Fertigungsaufträge“ oder im Projekt über „Liefertermine → Liefertermine bearbeiten“ trägt die Projektleitung nach der technischen Freigabe den Kundentermin in die Spalte „Liefertermin“ ein. Das Datum gilt nur für diesen Verteiler. Entspricht die Zusage dem vorbelegten Datum, „Termin fixieren“ wählen und bestätigen. Alternativ über den Pfeil im Fertigungsauftrag „Fester Kundentermin“ eintragen. Im Projekt erscheint „Liefertermine bearbeiten“ erst mit dem ersten zugeordneten Fertigungsauftrag. Ein leeres Feld übernimmt wieder den Projekttermin. Sobald für den Verteiler ein nicht stornierter Lieferschein oder dessen Entwurf vorliegt, ist das individuelle Datum gesperrt.

Der Fertigungsmonitor und die Fertigungsschritte folgen dem jeweils wirksamen Datum. Die Prozentanzeige für die Fertigung zählt erledigte Schritte ohne entfallene Schritte. Der Materialstand berücksichtigt reserviertes und bereits entnommenes Material. Bei vollständig bepreistem Bedarf wird der Anteil nach Einkaufswert gewichtet, andernfalls nach Deckung der einzelnen Positionen. 100 % gibt es erst, wenn alle Pflichtpositionen gedeckt sind. Bei fehlender Freigabe oder unklarer Zuordnung erscheint ein Hinweis.

### Platzhalter innerhalb eines Kalkulationsartikels (.407)

Unter „Produktpositionen“ ein Produkt wählen oder „Platzhalter hinzufügen“ verwenden. Das Häkchen „Platzhalter“ wechselt die Quelle einer Zeile. Freitext, Menge, Netto-EK je Einheit und genau einen Handelsfaktor H1 bis H6 angeben. Die H-Stufe verwendet den im Angebot hinterlegten Faktor. Reale Produkte und Platzhalter können in einem Artikel kombiniert werden. Für Platzhalter entsteht kein Lager- oder Bestellbedarf. Wenn später Material bestellt werden muss, vor der Übernahme in die Kalkulation das konkrete Produkt einsetzen. Bereits gespeicherte Angebotspositionen behalten den übernommenen Kostenstand.

### 27.12.2026 – Fertige Verteiler auswählen und Kundenrechnung prüfen (.411)

Unter **Technik → Fertigungsaufträge** den Filter **Fertig** wählen. Fertigprodukte aus demselben Kundenauftrag markieren und **Lieferschein für Auswahl** anklicken. Die Suite setzt die offene Menge der ausgewählten, eingelagerten Verteiler ein. Die übrigen Mengen bleiben null. Auswahl und Lagerort prüfen, Lieferschein vorbereiten, reservieren und erst bei tatsächlicher Übergabe ausbuchen.

Auf dem gebuchten Lieferschein öffnet **Rechnung zum Lieferschein** den Entwurf für vollständig mit diesem Beleg ausgelieferte Verteiler. Erneutes Öffnen führt zur vorhandenen Rechnung. Teilmengen desselben Verteilers, Retouren, Abschläge, unklare Zuordnungen und Nachträge auf den ausgewählten Verteilern erfordern die Prüfung über den Auftrag. Bei vollständiger Auslieferung mit beauftragtem Nachtrag die **Schlussrechnung vorbereiten**. Bereits gebuchte Vertragspositionen bleiben abgezogen. Auftrag, Rechnung und Versand bleiben getrennte Schritte.

Für eine XRechnung das Kundenformat und die Daten von Aussteller und Empfänger prüfen. Die Verteilerbezeichnung steht bei eindeutig zugeordneten Positionen im Rechnungstext. Die Suite übernimmt ein eindeutiges tatsächliches Lieferdatum. Mehrere verschiedene Liefertage vor der Abrechnung gesondert klären. Die [Prüfroutine für Angebot bis XRechnung](PRUEFUNG_ANGEBOT_XRECHNUNG_19.0.5.178.411.md) enthält die Testfälle und Grenzen.

### 27.12.2026 – Liefertag und Rechnungsbeträge (.412)

Wenn ein Nachtrag intern übernommen wurde und kein weiterer abzurechnen ist, bleibt **Rechnung zum Lieferschein** verfügbar. Bei einer Schlussrechnung zählt der Liefertag der tatsächlich noch abzurechnenden Verteiler. An unterschiedlichen Tagen gelieferte Positionen desselben Rechnungsumfangs müssen einzeln geprüft werden. Der Kalender der Firma bestimmt den Liefertag. Eine abweichende persönliche Zeitzone ändert ihn nicht.

Manuell veränderte Steuer- oder Bruttosummen und Abweichungen vom eindeutig gebuchten Liefertag blockieren die Buchung über die beiden geprüften Rechnungsaktionen. Die Rechnung zum Lieferschein prüft zusätzlich den genauen Positionstext. Ein geänderter Entwurf muss vor der Buchung berichtigt werden.


### 27.12.2026 – Objektnachlass und Abrechnungsabgleich (.413)

Der Objektnachlass wird bei neuen/synchronisierten normalen Angebotsentwürfen auch in den nativen Kundenpositionen berücksichtigt. Vor der Abrechnung wird bei Objektnachlass/Fracht die festgeschriebene Angebotsnettosumme mit den Vertragspositionen abgeglichen. Nicht abgebildete Fracht oder Rundungsdifferenzen dürfen nicht zu einer falschen Rechnung führen. Die automatische Rechnung zum einzelnen Lieferschein mit Fracht bleibt bis zur eindeutigen Frachtzuordnung gesperrt. Alte Aufträge nicht automatisch umschreiben. [Paketnachweis](OFFER_HEADER_BILLING_19.0.5.178.413.md).

### 27.12.2026 – Einkaufskonditionen bei Nachträgen (.414)

Unter „Bestellung vorbereiten“ kann der Einkauf bei offenem Bedarf für denselben Artikel den Lieferanten oder EK ändern und mit „Übernehmen und Kosten prüfen“ speichern. Die aktuellen Konditionen gelten für beide Stücklisten und die Materialanforderung. Eine vorhandene Nachtragskalkulation behält ihre ursprüngliche Einkaufsbasis. Der Kunden-VK, der dokumentierte Auftrag und die Abrechnung bleiben unverändert. Der Dialog erlaubt keine Änderung von Artikel oder Menge und löst keine Bestellung aus.

Für die Kundenbeauftragung im ursprünglichen Verkaufsauftrag „Beauftragung und Abrechnung“ öffnen und beim Nachtrag „Kaufmännisch prüfen“ wählen. Erst nach tatsächlicher Zustimmung des Kunden den Nachweis eintragen und „Kundenbeauftragung dokumentieren“ wählen. Der Versand allein belegt keine Beauftragung.

### 27.12.2026 – Angebotskopie, vollständige Nachtragsprüfung und Zeitansatz (.415)

Bei neuen Kopien und Revisionen erzeugt die SAB-P-Kalkulation ihre Verkaufszeilen genau einmal. Manuell erfasste Verkaufszeilen bleiben erhalten. Bei einem älteren Nachtrag mit ungeklärten zusätzlichen Verkaufszeilen und abweichender Nettosumme erscheint ein Prüfhinweis. Vorhandene Angebote und dokumentierte Kundenbeauftragungen werden nicht verändert.

„Kaufmännisch prüfen“ zeigt neue Positionen und Mehrmengen mit bisheriger und neuer Menge, Differenz, Stück-VK, Mehrpreis und gemeinsamem Nettowert. Nach der Entscheidung sieht man den festgeschriebenen Umfang. Zeiten über acht Stunden je Einheit sind hervorgehoben.

Beim Kalkulationsartikel werden Montagezeit, Zusatzzeit und Gesamtzeit in Minuten angezeigt. Die Zusatzzeit wird addiert. Eine Zeitkorrektur im einzelnen Nachtragsentwurf ändert weder den Artikelstamm noch den ursprünglichen Auftrag. Bei einer Mehrmenge gilt der bereits vereinbarte Stückpreis der zugehörigen Ausgangsposition.

### 27.12.2026 – Fertigungsliste und Auslieferungsfreigabe (.416 und .417)

Zum Bestätigen der Auslieferungsfreigabe braucht die Projektleitung auch Leserechte für den zugehörigen Kundenauftrag. Wer nur den Fertigungsstand melden darf, kann die Freigabe nicht selbst erteilen. Nach der Freigabe entfällt der Verteiler auch für diese Person in der offenen Fertigung. Die Zugriffsrechte auf Verkaufsdaten bleiben unverändert.

Unter „Technik → Fertigungsaufträge“ ist „Offene Fertigung“ voreingestellt. Solange die Auslieferungsfreigabe aussteht, bleibt auch ein fertiger Verteiler sichtbar. Mit bestätigter Freigabe entfällt er in der aktiven Liste und beim nächsten Aktualisieren im Fertigungsmonitor. Die übrigen Verteiler desselben Auftrags behalten ihren eigenen Stand. Eine ungültige frühere Freigabe erfordert eine neue Prüfung.

Freigegebene Verteiler bleiben unter „Projekte → Projekt öffnen → Auslieferungsfreigaben“ erreichbar. In der Fertigungsliste lassen sich alle Aufträge durch Entfernen des Filters „Offene Fertigung“ anzeigen. Die Auslieferungsfreigabe selbst erzeugt keine Lagerbewegung und keine Rechnung. Auch bei einer Teillieferung wird die Restmenge im Lieferdialog geführt.

Die Projektleitung kann direkt in der Verteilerzeile „Protokolle vorbereiten“ oder bei vorhandenen Dokumenten „Protokolle öffnen“ wählen. Im Fertigungsauftrag sind dieselben Funktionen verfügbar. Die Vorbereitung erzeugt Vorlagen. Prüfergebnisse müssen tatsächlich erfasst und geprüft werden.

Unter „Technik → Protokolle“ erscheinen zunächst die Verteiler mit der Zahl ihrer Dokumente. Der Pfeil öffnet die Blätter eines Verteilers. Die Gruppierung verwendet die konkrete Verteilerstückliste, sodass gleichnamige Verteiler getrennt bleiben. In der Spalte „Verteiler / Schrank“ ist bei mehreren Schränken die laufende Nummer sichtbar. Die gewünschten Zeilen markieren und „Ausgewählte Blätter einzeln drucken / speichern“ wählen. Vorlagen, Blattformat, Drucker und Kopien folgen den vorhandenen Druckprofilen.

### 27.12.2026 – Vom technischen Nachtrag zur Kundenentscheidung (.418)

In der offenen Revision unter „Technische Nachträge“ Material und Angebotstext vergleichen. „Text und Zeit korrigieren“ ändert den Entwurf. Die kaufmännische Gesamtübersicht enthält auch Mengenänderungen bestehender Auftragspositionen. Die freigegebenen Originalpositionen und Stammdaten bleiben unverändert.

Der Versandstatus und die Kundenentscheidung sind getrennt. „Im Postausgang“ bedeutet, dass Odoo den Versand eingeplant hat. „Status aktualisieren“ prüft den Stand. Der Testversand führt ausschließlich zur Testadresse. Bei Versand außerhalb von Odoo lässt sich der tatsächliche Versand mit Datum und Nachweis zum geprüften Angebotsstand erfassen. Das versendet keine E-Mail. Ein laufender Versand kann nicht manuell als erledigt markiert werden.

„Kaufmännisch prüfen“ öffnet die aktuelle Revision direkt aus der Kopfzeile, dem technischen Reiter oder aus der Angebotszeile am Hauptauftrag. Prüfen ist auch vor dem Versand möglich. Die Vertriebsleitung dokumentiert erst nach tatsächlicher Zustimmung den Nachweis der Kundenbeauftragung und bestätigt den geprüften Mehrpreis. Die Rechnungsrolle darf prüfen. Der Hauptauftrag bleibt der einzige Verkaufsauftrag.

### 27.12.2026 – Auslieferungsfreigaben und Nachbuchungen (.419)

Unter „Projekte → Projekt öffnen → Auslieferungsfreigaben“ stehen je Fertigungsauftrag die technische Freigabe und die Buchungen für Entnahmen, Ist-Zeit und Einlagerung nebeneinander. Auch bereits freigegebene Verteiler bleiben hier erreichbar. Die Zeile öffnet den Auftrag mit den Einzelheiten. Aus dem Lieferscheindialog führt „Arbeitsstand“ zur gleichen Prüfung.

- „Material nachholen“ zeigt für diesen Verteiler den offenen Bedarf, Reservierungen und mögliche Fehlmengen. „Kommissionierliste vorbereiten“ übernimmt freie Positionen oder öffnet die vorhandene Einzelliste. Sammellisten gesondert im Lager bearbeiten. Liste drucken, Ist-Mengen prüfen und Entnahmen buchen. Restmengen bleiben offen. Fremde Reservierungen bleiben unangetastet.
- „Zeit nachtragen“ zeigt vorhandene Zeiten und erledigte Schritte ohne eigene Zeitbuchung. Einen vorhandenen Entwurf prüfen oder für eine neue Buchung den erledigten Schritt, den ausführenden Mitarbeiter, den tatsächlichen Arbeitstag und die Ist-Stunden angeben. Bereits gemeinsam erfasste Stunden nicht doppelt buchen. Nach Bestätigung „Zeit buchen“ wählen.
- Sobald Material vollständig gebucht und bewertet ist, mindestens eine Ist-Zeit vorliegt und kein Zeitentwurf offen ist, kann die Lagerverwaltung mit Projektleitungsrechten über „Einlagern“ die Herstellkosten und die tatsächliche Fertigstellung prüfen. Erst die bestätigte Einlagerung erzeugt das zugehörige Fertigprodukt. Im Lieferscheindialog bei Bedarf „Verteiler neu laden“ wählen.

Die physische Freigabe bleibt eine eigene Entscheidung. Sie erzeugt keine Entnahmen, Zeitbuchungen, Einlagerungen oder Lieferungen. Eine Nachbuchung über diese Ansicht ist nach Einlagerung oder bei vorhandenem aktivem Lieferbeleg gesperrt.

### 27.12.2026 – Voraussetzung für die Einlagerung (.420)

Fehlt in der aktuellen Firma eine sichtbare Produktkategorie mit FIFO oder Durchschnittskosten, sieht die Lagerverwaltung mit Projektleitungsrechten den Hinweis bereits in der Auslieferungsfreigabe. Der Einlagerungsdialog bietet nur diese Kostenmethoden zur Auswahl. Die Produktverwaltung kann im gleichen Feld über „Erstellen und bearbeiten“ eine neue Kategorie mit der betrieblich freigegebenen Bewertung anlegen. Bestehende Artikel und Kategorien bleiben unverändert.

### 27.12.2026 – Direkter Lieferschein und Rechnungsvorschlag (.421)

Für die direkte Auslieferung entfällt die Einlagerung aus den Abschnitten .419 und .420. Für bereits eingelagerte Verteiler gilt weiterhin der vorhandene Lagerweg.

1. In „Projekte → Auslieferungsfreigaben“ den fertiggestellten Verteiler freigeben. Bedarfe und Zeiten bleiben zur Kontrolle sichtbar. Nur tatsächlich fehlende Buchungen nachholen. Ein vorhandener Direktentwurf lässt diese Korrekturen bis zur Übergabe zu.
2. In der Zeile „Lieferschein“ wählen oder mehrere freigegebene Verteiler desselben Auftrags markieren und „Lieferschein für Auswahl“ anklicken. Auch „Lieferschein erstellen“ im Angebot führt zur Auswahl des zugehörigen Hauptauftrags. Ein erneuter Aufruf öffnet den bestehenden Beleg.
3. Der druckbare Entwurf enthält pro Verteiler eine Position mit der offenen Stückzahl. Er bindet die Liefermenge. Die Suite legt beim ersten direkten Entwurf je Firma einen internen, nicht bestandsgeführten Artikel an. Es gibt keine Schrankbewertung und keine erneute Materialentnahme.
4. Erst bei tatsächlicher Übergabe „Auslieferung bestätigen“. Die Suite dokumentiert Benutzer und Zeitpunkt. Einen ungenutzten Entwurf stornieren. Nach Übergabe eine Rücknahme gesondert erfassen.
5. „Rechnungsvorschlag“ zeigt je Verteiler den letzten zuordenbaren Kundenversand und die beauftragten Nettowerte. Postausgang und Testmails zählen nicht als Kundenversand. Fehlende Nachweise und Differenzen prüfen, begründen und bestätigen. Offene Nachträge zuerst kaufmännisch klären. Der Vorschlag allein erteilt keine Kundenfreigabe. Bei beauftragten Nachträgen gilt die Schlussrechnung über den vollständig gelieferten Auftrag. Die endgültige Buchung prüft die Belege und den geprüften Stand erneut.

### Späterer Betrieb mit Docker Desktop

Entwicklungsziel bleibt eine auf Odoo 19 Community installierbare SAB-P Suite mit PostgreSQL. Die Integrationstests nutzen bereits Container für beide Komponenten. Für einen Desktop-Piloten eine getrennte leere Testdatenbank, dauerhafte Speicher für Datenbank und Odoo-Dateien, rein lokalen Zugriff sowie gesperrten externen Mailversand vorsehen. Vor einem Wechsel verwendete Enterprise-Funktionen und die Übernahme der benötigten Daten einzeln prüfen. Eine wiederhergestellte Sicherung inklusive Dateianhängen und ein vollständiger Test vom Angebot bis zur E-Rechnung gehören zur Abnahme.


### 28.12.2026 – Zusatzkosten ohne Schranklager und aktueller Herstellkostenstand (.442)

Im Fertigungsauftrag nach gebuchter Direktlieferung unter Ist-Kosten „Zusatzkosten der Direktlieferung belegen / korrigieren“ wählen. Für den gesamten Verteiler den belegten zusätzlichen Netto-Hilfsmaterial-EK und weitere zulässige, noch nicht in Materialentnahmen oder Lohn enthaltene Herstellkosten eingeben. Belegreferenz und Begründung auch bei null angeben und den vollständigen Stand bestätigen. Ein späterer neuer Prüfstand ersetzt nur den aktuellen Vergleich; alle früheren Prüfstände bleiben sichtbar. Kein Lagerzugang und keine Finanzbuchung.

„Verteiler auswerten“ zeigt die aktuellen nachgewiesenen Direktkosten und den belegten Gesamtwert inklusive Zusatzkosten getrennt vom historischen gebuchten Herstellwert. Bei fehlendem Nachweis bleibt der Gesamtwert ausdrücklich offen. Bei optionaler Einlagerung stammt der Zusatzkostenstand aus der damals bestätigten Kostenaufteilung; keine nachträgliche automatische Wertänderung.


### 28.12.2026 – Zusatzkosten nach Einlagerung (.443)
Im Fertigungsauftrag unter Ist-Kosten „Zusatzkosten nach Einlagerung korrigieren“ wählen. Ausgang sind die bei Einlagerung bestätigten separaten Zusatzkosten. Den gesamten aktuellen Zusatzkostenstand mit Belegreferenz und Begründung bestätigen; frühere Stände bleiben unverändert sichtbar. Die Verteilerauswertung zeigt den aktuellen belegten Gesamtwert und die Abweichung zum gebuchten Herstellwert. Keine nachträgliche Lager- oder Finanzbuchung. Unklare Altbelege zuerst gesondert klären.


### 28.12.2026 – Fertigprodukt-Bestands- und Werthistorie (.444)
Im Fertigungsauftrag „Bestands- und Werthistorie“ wählen, um native Lagerbewegungen des eingelagerten Fertigprodukts mit Bewegungswert, Restmenge und Restwert zu prüfen. Unter Ist-Kosten wird die belegte rechnerische Abweichung in eingelagerten und bereits ausgelieferten Anteil getrennt, wenn alle Mengen und Werte eindeutig übereinstimmen. Bei Rücknahmen, fehlenden Nachweisen oder nicht übereinstimmenden Bewegungen bleibt die Aufteilung ungeklärt. Keine finanzielle Buchung; keine historische Bewegung verändern.


### 28.12.2026 – Native Wertkorrektur vor Auslieferung (.445, Kandidat)
Fertigungsauftrag → Ist-Kosten → „Herstellwert im Lager korrigieren“. Nur vollständiger Bestand ohne Lieferung/Rechnung/verbundene Finanzbuchung mit periodischer FIFO-/AVCO-Bewertung; Projektleitung, Lagerverwaltung und Buchhaltungsleitung erforderlich. Nachgewiesene Kosten bestätigen; native Odoo-Wertkorrektur mit nachvollziehbarem Beleg, ursprünglichen SAB-P-Herstellwert und Menge erhalten. Aktuellen nativen Wert und Restabweichung in der Verteilerauswertung prüfen. Keine automatische Finanzbuchung; Abschluss und ausgelieferte/retournierte Sonderfälle gesondert klären. [Nachweis](FINISHED_NATIVE_REVALUATION_19.0.5.178.445.md).


### 28.12.2026 – FIFO-Restbestandskorrektur nach Teilversand (.446, Kandidat)
Fertigungsauftrag → Ist-Kosten → Herstellwert im Lager korrigieren. Bei periodischer FIFO-Bewertung auch nach eindeutigem Teilversand mit verbleibendem Bestand, ohne offene Lieferung, Rücknahme, Rechnung oder Finanzbuchung. Im Dialog werden die tatsächliche Wertkorrektur des Lagerbestandes und die weiterhin offene Differenz ausgelieferter Stück getrennt angezeigt. Historische Ausgangsbewegungen bleiben unverändert. Finanzbuchhaltung separat klären. [Nachweis](FINISHED_PARTIAL_FIFO_REVALUATION_19.0.5.178.446.md).


### 28.12.2026 – .447: Fertigprodukt-Finanzbelege und Bestandskonten getrennt prüfen (Kandidat)
Prioritäten 1/2: .446 Schnelltests 52352829341 und Community 52352829409 completed/success; gelesener Job 161924636592: 629 reguläre native Tests, 0 Fehler, einschließlich FIFO-Teilkorrektur, drei Aggregationsproben, Mindestbestand und Community-GUI PASS. Im Fertigungsauftrag direkter Zugriff auf tatsächlich gebuchte produkt-/bewegungsbezogene Finanzjournalzeilen und separat auf native Bestandskonten der aktiven Firma einschließlich nicht produktbezogener Abschlussbuchungen. Rollen Projektleitung, Lager- und Buchhaltungsleitung; keine automatische Zuordnung oder Finanzbuchung, kein Abzug von der offenen Herstellwertabweichung allein aus einem Konto-Beleg. 7 isolierte Methodenprüfungen und Python-/XML-Fragmente erfolgreich; native Kandidatenregression und Enterprise-GUI offen. [Nachweis](FINISHED_FINANCE_REVIEW_19.0.5.178.447.md).


### 28.12.2026 – .448: kaufmännische Prüfentscheidung für ausgelieferte Fertigprodukte (Kandidat)
Prioritäten 1/2: .447 Schnelltests 52362567603 und Community 52362567625 completed/success; Job 161958011973: 629 reguläre native Tests, 0 Fehler, drei Aggregationsproben und Community-Matrix-GUI PASS. Im Fertigungsauftrag ist bei eindeutigem periodischem Bewertungsstand und abgestimmtem Lagerrest eine versionierte kaufmännische Prüfentscheidung für die rechnerische Abweichung ausgelieferter Stück möglich. Drei Entscheidungen: bereits berücksichtigt, Korrektur erforderlich, gebuchte Korrektur geprüft. Gebuchte Aufwandsbelege, Begründung, Prüfstand, Bearbeiter und Zeitpunkt werden dokumentiert; keine automatische Finanzbuchung oder Verrechnung. Acht lokale isolierte Entscheidungsprüfungen sowie Syntaxfragmente erfolgreich; native Kandidaten-CI und Enterprise-GUI offen. [Nachweis](FINISHED_FINANCE_DECISION_19.0.5.178.448.md).


### 28.12.2026 – .449: Fertigproduktbestand und kaufmännischer Prüfstand in der Verteilerauswertung (Kandidat)
Prioritäten 1/2: .448 Schnelltests 52373173849 und Community 52373173875 success; gelesener Job 161994377504: 629 native Tests, 0 Fehler, drei Aggregationsproben, Mindestbestand und Community-Matrix-GUI PASS. Verteilerauswertung zeigt jetzt nachgewiesenen Lagerrest, ausgelieferte Stückzahl und getrennte rechnerische Wertdifferenzen samt aktuellem kaufmännischem Prüfstand. Keine automatische Verrechnung oder Finanzbuchung, unbekannte Werte nicht als Null; direkte Navigation zu den leseberechtigten Fertigungsaufträgen. 11 isolierte Methodenprüfungen erfolgreich, native Kandidatenregression und Enterprise-GUI offen. [Nachweis](FINISHED_EVALUATION_FINANCE_STATUS_19.0.5.178.449.md).

### 28.12.2026 – .450: Materialpreiswarnung bei unvollständiger Angebotsbasis (Kandidat)
Der bestehende Angebotskopf vergleicht nur eindeutig rekonstruierbare eingefrorene Material-EK; keine Gesamtempfehlung bei fehlenden historischen Kostenbelegen. 12 isolierte Prüfungen bestanden; native Kandidaten-CI und Enterprise-GUI offen. [Nachweis](OFFER_PRICE_SNAPSHOT_RECONCILIATION_19.0.5.178.450.md).


### 29.12.2026 – .451: Folge-AB mit aktueller Bestellung abgleichen (Kandidat)
Ausgang .450: Schnelltests 52402339854 und Community 52402339851 success, 630 native Tests ohne Fehler, alle Aggregationsproben, Mindestbestand und Community-GUI PASS. Folge-AB muss sowohl gegen ursprüngliche Freigabebasis als auch aktuelle Bestellung geprüft werden; EK-Änderung nach Wareneingang/Rechnung gesperrt. 15 isolierte Methodenprüfungen erfolgreich; native Kandidatenabnahme/Enterprise-GUI offen. [Nachweis](SUPPLIER_CONFIRMATION_CURRENT_ORDER_19.0.5.178.451.md).


### 29.12.2026 – .452: AB-Freigabe mit getrennter Rolle und aktuellem Positionsvergleich (Kandidat)
Ausgang .451, SHA 2a648d21b8535e3b26e0c5b9913c21a8a7fd06a8: Schnelltests 52412739214 und Community 52412739298 erfolgreich; aus Job 162128557872 631 native Tests ohne Fehler, alle drei Aggregationsproben, Mindestbestand und Community-Matrix-GUI PASS. Reine Bestellfreigeber waren durch den allgemeinen Schreibschutz auch beim vorgesehenen AB-Button gesperrt. Eng begrenzter serverinterner Schreibumfang für tatsächlich geänderte AB-Felder, keine zusätzlichen ACLs, keine Erhöhung mittels sudo. Aktueller und ursprünglicher Bestellstand sichtbar, unveränderte Lieferzeitpunkte bleiben erhalten, Mengenänderungen müssen die bestehende Artikel-Ampel erneut bestehen oder die Transaktion wird zurückgerollt. 11 lokale isolierte Prüfungen des neuen Helfers erfolgreich; native Kandidatenregression und Enterprise-GUI offen. [Nachweis](SUPPLIER_CONFIRMATION_APPROVER_SCOPE_19.0.5.178.452.md).
