# SAB-P: parallele Entwicklungs- und Abnahme-Pakete – 07.12.2026

## Nachweisgrundlage

- Arbeitsbranch: `agent/leitfaden-gesamtstand`; `main` und Produktivdatenbank sind tabu.
- Grüne Ausgangsbasis: Odoo.sh-Screenshot und Auszug vom 07.12.2026 zu `692df6fc`; im Log: `0 failed, 0 error(s) of 368 tests`. Dies ist **kein** Nachweis für spätere Commits.
- Einkaufsfreigabe-Fix: `5fadd072`, Modulversion `19.0.5.114.0`: automatische Alt-Freigabe entfernt, neuer Odoo-Regressionstest. Isolierte GitHub-Actions grün; Odoo.sh-Integration für diesen SHA **noch nicht bestätigt**.
- Die neue isolierte Vertragsprüfung in `tools/test_purchase_release_contract.py` sichert zentralen Quellcode gegen eine Wiedereinführung der automatischen Freigabe ab. Sie ersetzt keine echte Odoo-Berechtigungsprüfung.

## Paket A: Einkaufsfreigabe – Odoo-Integration (P1)

1. Odoo.sh-Build `5fadd072` mit SHA und vollständigem Testabschluss nachweisen.
2. Altes technisch freigegebenes Beschaffungspaket ohne `purchase_release_state=released` darf über Odoo-`purchase.order` keine Bestellung erzeugen; keine Änderung von `purchase_released_at` oder `purchase_released_by_id`.
3. Rechtmäßig freigegebene Pakete funktionieren weiterhin; getrennte Rollen Einkauf/Freigeber bleiben erhalten.
4. Normale, nicht mit SAB-P verknüpfte Odoo-Bestellungen dürfen keine SAB-P-Sondersperren erhalten.

## Paket B: Mindestbestände und Überbestellung (P1)

- Mehrere Anforderungen desselben Produkts, auch projektübergreifend: optionales Auffüllen bis Mindestbestand **nur einmal**, mit dokumentierter Zuordnung des Zusatzbedarfs.
- Bereits bestellte, aber noch nicht gelieferte Positionen über `purchase.order.line` berücksichtigen; stornierte Bestellungen nicht anrechnen.
- Teilwareneingänge/Retouren, `stock.move` und `stock.picking` berücksichtigen, ohne Doppelzählung.
- Optionale Stücklistenpositionen nicht als verbindlichen Fehlbestand werten.
- Bestände/Bestellungen strikt nach Unternehmen, Lager und Produkt abgrenzen.
- Mindestbestellmenge und Verpackungseinheit nur anzeigen, nicht stillschweigend aufrunden.
- Für alle Fälle Odoo-Integrationstests; **kein** risikoreicher Eingriff in Buchungs-/Bestellmengen vor dem nachweislich grünen Ausgangsbuild.

## Paket C: Fertigung, Dokumente, Portal (P2)

- Tatsächliche Bedienwege (Browser/Tablet) anhand `docs/FERTIGUNGSDRUCK_TYPENSCHILD_SAMMELSTAND.md` und `docs/PROTOKOLLERSTELLUNG_SAMMELSTAND.md` prüfen.
- Pro physischem Schrank eigenständiger Typenschild-/Dokumentdatensatz; alle Druck-Snapshots und Revisionen erhalten.
- Kundenportal ausschließlich mit explizit freigegebenen Dokumenten; keine Einkaufspreise und internen Kalkulationen offenlegen.

## Paket D: Produktivabnahme / Daten (P2)

- Bestehende Datenbank explizit upgraden, auf einer produktionsnahen Kopie prüfen, reale ABB-DATANORM-Daten und Altkalkulation vergleichen.
- Lageranfangsbestände, Echtbenutzer, Rechte, Kundenkonten und Rollback auf Kopie praktisch testen.
- Ergebnis jedes Pakets mit Datum, SHA, getrennter Angabe **isolierte CI** vs. **echte Odoo.sh-Integration** dokumentieren.

## Regeln für gleichzeitige Arbeit

Unabhängige Analysen, Regressionstests und Dokumentation parallel vorbereiten. GitHub-Änderungen jedoch in kontrollierten Commits hintereinander übernehmen, jeden SHA prüfen und den neuen Odoo.sh-Status zuordnen. Kein Merge nach `main` und keine Produktivänderungen ohne vollständige fachliche und technische Abnahme.

## Abgegrenztes Bedienpaket am 09.12.2026

`19.0.5.161.0` ergänzt ausschließlich den sofort geöffneten Lieferantenauswahldialog
des Einkaufswizards, dessen isolierte Frontendprüfungen, Asset-/Viewanbindung und
Dokumentation. Ausgangs-HEAD ist `5647cbeb06055fb6e95395f8f8b220d816f74120`
(`19.0.5.160.0`). Die drei seit `95697df7` hinzugekommenen Mindestbestandspakete
wurden vor Beginn geprüft und unverändert in den isolierten Arbeitsstand übernommen.
Frontendimplementierung, unabhängige Prüfung und isolierte Laufzeitprüfung sind
getrennt; nur der koordinierende Lauf aktualisiert den Branch mit erwartetem HEAD.
Keine zweite Umsetzung der laufenden Mindestbestandsarbeiten, keine Änderung an
Bestell-/Buchungshistorie und keine zusätzliche technische Freigabe.

## Operative Lageranbindung am 10.12.2026

Paket `19.0.5.176.0` beginnt auf geprüftem HEAD
`6197ec69122927f734a97e4c37b59025e09b0073` (`19.0.5.175.0`). Die bisherige
Entwicklungsautomation ist pausiert; der sofortige Lauf im neuen Chat besitzt
dieses Paket. Isolierter Checkout, getrennte Testdatenbank und nur ein
koordinierender Branch-Schreiber. Andere Arbeitsverzeichnisse bleiben erhalten.

Umfang: tatsächlicher Wareneingang, Rücksendung, Kommissionierung und
Projektzuordnungsliste bei abweichenden Bestell-Verpackungseinheiten. SAB-P führt
Mengen und Einstandspreise weiterhin in der Einheit der Materialanforderung;
unpassende Referenzeinheiten werden abgewiesen. Bestehende Lagerbuchungen und
Bestellhistorie werden nicht nachträglich umgeschrieben. Die vorbereiteten
Mindestbestands- und Transaktionsbausteine werden nicht parallel neu entwickelt.
Vor Veröffentlichung sind Syntax, Regressionen und isolierte echte Odoo-Tests
sowie der unveränderte erwartete Remote-HEAD zu prüfen.

Prüfabschluss dieses Pakets: 464 isolierte Python-Tests, 65 JavaScript-Prüfungen,
28 gezielte und anschließend 239 vollständige Community-Tests erfolgreich.
Sechs neue Tests reproduzieren den Fehler auf Version 175 und bestehen auf 176.
Die Entwicklungs- und Testagenten haben ihre abgegrenzte Arbeit beendet;
Veröffentlichung ausschließlich durch den koordinierenden Lauf. Nächste
operative Aufgabe ist die gemeinsame Mindestbestandsauffüllung; Details und
offene Grenzen im [Paketnachweis](STOCK_UOM_BRIDGE_19.0.5.176.0.md).

## Unabhängiger nativer Historienabgleich am 10.12.2026

Der Nutzer hat ausdrücklich auf zwei gleichzeitig arbeitende Chats hingewiesen.
Dieser Lauf hat deshalb ausschließlich den privaten lesenden Historienadapter
und dessen isolierte/native Tests bearbeitet. Das parallel belegte operative
Einheitenpaket 176 und dessen Checkout wurden nicht verändert.

Die erste Analyse begann auf `6197ec69122927f734a97e4c37b59025e09b0073`.
Nach Veröffentlichung von Paket 176 wurde dessen kompletter Diff geprüft und
der finale eigene Checkout neu auf
`e568fba2b9a6189dfa2d5cd24c2b919acf111938` angelegt. Sämtliche Modelländerungen,
Testimporte, CI-Testziele und Dokumentationsänderungen aus 176 bleiben erhalten.
Die Modulversion des zusammengeführten Arbeitsstands ist `19.0.5.177.0`.
Es entsteht kein Mergecommit.

Zuständigkeiten innerhalb dieses Laufs: Adapterimplementierung/-review,
isolierte Regressionen und eigene synthetische Odoo-Laufzeit getrennt;
ausschließlich der koordinierende Lauf veröffentlicht. Abschluss: 489 isolierte
Tests und 248 echte Odoo-Upgrade-Tests erfolgreich, Quellen während des Laufs
unverändert, eigene Testdatenbank beendet. Die zwei GitHub-Läufe und Odoo.sh-Build
43715512 der Basis 176 waren vor Veröffentlichung abgeschlossen.

Ein gebündelter Branch-Update darf nur mit erneut geprüftem erwartetem HEAD
`e568fba2b9a6189dfa2d5cd24c2b919acf111938` erfolgen. Bei abweichendem Remote-HEAD
zuerst neue Änderungen prüfen und integrieren; keine erzwungene Überschreibung.
Die Historienfunktion bleibt privat und rein lesend. Operative gemeinsame
Mindestbestandsauffüllung und Versandwarteschlange bleiben gesonderte Pakete.
Siehe [Paketnachweis 177](MINIMUM_STOCK_BOUND_RECEIPT_ADAPTER_19.0.5.177.0.md).

## Unabhängige operative RFQ-Regressionen (10.12.2026)

Basis `2c49eac021d03e95888c192134f48e311d367a2b` (177.0), geprüft über
GitHub einschließlich tatsächlicher Workflowlogs. Dieses unabhängige Paket
ändert ausschließlich Tests, Testauswahl, CI-Diagnose und Dokumentation; keine
Mengenlogik, kein Lager-/Versandmodell und keine Bestandsdaten. Der vorherige
Historienadapter und operative Einheitenfix werden unverändert übernommen.
Ein zusätzlicher Odoo.sh-Build entsteht nur zusammen mit dem gebündelten
Testpaket, nicht durch einzelne Dateien. Der getrennte Solltestlauf verwendet
ausschließlich die frische isolierte CI-Datenbank. Die tatsächliche operative
Korrektur bleibt einem gesondert abgegrenzten, laufzeitgeprüften Paket vorbehalten.
Details [Prüfpaket](MINIMUM_STOCK_SHARED_OPERATIONAL_TESTS_2026-12-10.md).

## Abgegrenzte Projektzuordnungsliste (10.12.2026)

Patch 177.1 auf `516190512c1b4328bdfc77a0b5661c341632d3c6`: ausschließlich Zuordnungsliste, bestehende Testklasse, isolierte Regressionen und Dokumentation. Keine Änderung der gemeinsam bearbeiteten Mindestbestands-/Bestellmengenlogik, der Reservierung, des Historienadapters oder historischer Daten. Die zwei separaten Mindestbestands-Solltests sind in der Ausgangs-SHA reproduziert; der Korrekturweg bleibt einem eigenständigen Paket vorbehalten. [Nachweis](RECEIPT_ASSIGNMENT_MULTI_MOVE_19.0.5.177.1.md).

## Abgegrenzte Firmenprüfung nativer Bestellvorschläge (10.12.2026)

Patch 177.2 auf `ad1ddf4458c8ca708ac877e446a22cb887849ed3`: native Bestellvorschlagserzeugung prüft die aktive Einkaufsfirma gegen sämtliche tatsächlich gewählten Bedarfe; fremde Kontextvorgaben werden vor Lieferantenauswahl bzw. Bestellerzeugung abgewiesen. Explizite Firma im neuen Bestellentwurf. Kein Eingriff in Mengen, Lager, historische Belege, Mindestbestandsplaner oder parallele Bestellmengenarbeiten. Sechs isolierte Methodenkörperprüfungen erfolgreich, zwei native Regressionen für die reguläre CI ergänzt. Odoo.sh-Ausgangsbuild nicht live prüfbar; daher keine riskante Änderung der Bestellmengenlogik. [Nachweis](NATIVE_PURCHASE_COMPANY_SCOPE_19.0.5.177.2.md).

## Abgegrenzte Bedarfsidentität nativer Bestellpositionen (10.12.2026)

Patch 177.3 auf c2d5a9024412762f6f4e0643ba0f6f147707fbab: operative
Batch-Duplikat- und aktive Vorwärtslinkprüfung, isolierte Tests und zwei
native Regressionen. Keine Mengenänderung und keine Historienkorrektur.
Kein aktueller Odoo.sh-Ausgangsbuild verfügbar; keine riskante Änderung
der Bestellmengenlogik. [Nachweis](NATIVE_PURCHASE_REQUIREMENT_IDENTITY_19.0.5.177.3.md).

## Abgegrenzter Schreibschutz bestehender nativer Bedarfsidentitäten (10.12.2026)

Patch 177.4 auf 33e98801dc192d635851f1d14b84e501179b4704: ausschließlich bestehender Positionsguard, isolierte/native Regressionen und Dokumentation. Keine Änderung der Mengen-/Lagerdisposition oder der noch gesammelten UI-/Bestellgruppierungswünsche. Vorhandene Bedarfsrelation auf einer bereits angelegten nativen Bestellzeile kann nicht direkt ersetzt, entfernt oder nachträglich gesetzt werden; erlaubte Bestellkopfwechsel bleiben unverändert. [Nachweis](NATIVE_PURCHASE_REQUIREMENT_IMMUTABILITY_19.0.5.177.4.md).

## Benutzerkorrekturen – Layout 178.0 (10.12.2026)

Ausgangs-SHA 183463f638ff32ea529a35430a85ee2f020dc865; ausschließlich neues Backend-SCSS, Asset-Registrierung, Regression und Dokumentation. Keine Änderung der Mengen-/Buchungs-/Bestell-/Berechtigungslogik. Vorhandenes Angebotspanel bleibt erhalten. Fünf Benutzerpunkte priorisiert, siehe [Benutzerabnahme](BENUTZERABNAHME_2026-12-10.md). Die weitere Entwicklungsautomation ist laut aktueller Aufgabenübersicht pausiert; vor jeder Änderung HEAD erneut prüfen.

## Benutzerkorrekturen – Restlieferungsentscheidung 178.1

Abgegrenztes Teilpaket auf e84c7938344aa765ead97c3ae8457635680bb468: native Wareneingangs-/Backorder-Entscheidung, Hinweistexte, bestehende Regressionen und Dokumentation; keine Bestellaggregation, kein Eingriff in historische Lagerbewegungen. Kein authentifizierter Odoo.sh-Zugang in diesem Lauf. Vor weiterer Änderung HEAD erneut prüfen.

## Abgegrenztes Angebotslayout 19.0.5.178.2 (10.12.2026)
Ausgangs-SHA 7b743586950a1cda7407a1307be72c358339c8f4. Nur Formularstruktur, betroffener View-XPath, Regressionen und Dokumentation. Keine parallele Veränderung von Bestell-, Wareneingangs- oder Materialmengenlogik. Vor weiterer Änderung HEAD erneut prüfen. Kein Odoo.sh-Login in diesem Lauf; native CI/GUI-Abnahme offen.


## Nullmengen-Sperre 19.0.5.178.3 (10.12.2026)
Ausgangs-SHA e4aa0c77494ac582c9adf4f1ced29e521e8aead7; isolierter Arbeitsstand, ausschließlich Guard an den beiden nativen Wareneingangsgrenzen, Tests und Dokumentation; keine Mengenhistorie verändert, keine Aggregation oder Restmengenreparatur. Vor weiterem Paket HEAD erneut prüfen. Kein direkter Git-/Odoo.sh-Zugang in diesem Lauf; GitHub-API verfügbar. [Benutzerabnahme](BENUTZERABNAHME_2026-12-10.md).

## Fehlender Restwareneingang 19.0.5.178.4

Ausgangs-SHA 664e51878c8d9f6730bef5c4e0bc5fbbe9398e49; isolierter Arbeitsstand ausschließlich Mengenlückenanzeige, explizite native Wiederherstellung direkter Lieferanteneingänge, Regressionen und Dokumentation; globale automatische Upgrade-Reparatur entfernt. Keine Aggregation, keine historische Buchung, kein NTG-Eingriff. Native CI/GUI/Parallelabnahme des Kandidaten offen, kein authentifizierter Odoo.sh-Zugang. [Benutzerabnahme](BENUTZERABNAHME_2026-12-10.md).

## Wareneingang Sammelbefehle 19.0.5.178.5

Ausgangs-SHA 95f2a92a6023dd2bba3c66da13bbdabb51dab72e; isolierter per SHA gelesener Kandidat, nur Guard in bestehendem Wareneingangsmodell, zwei native und neun isolierte Regressionen, Manifest und Nachweisdokumentation. Keine Aggregation, NTG-, Mindestbestands- oder historische Datenänderung. Vor weiterem Paket HEAD erneut prüfen. Kein authentifizierter Odoo.sh-Zugang; native CI des Kandidaten offen.

## Native Wareneingangs-CI-Korrektur 19.0.5.178.6

Ausgangs-SHA `5019e65d6e1759cb2202d309b9cf8edc3e03ee85`; isolierter SHA-basierter Arbeitsstand ausschließlich Guard-Feldkompatibilität, synthetische Testfixture, Regression, Manifest und Nachweise. Keine parallele frühere Entwicklungsautomation aktiv; kein lokales Odoo oder authentifizierter Odoo.sh-Zugang. Vor weiterer Änderung HEAD erneut prüfen. Keine Aggregation oder historische Datenänderung.

## Wareneingangsübersicht 19.0.5.178.7
Ausgangs-SHA `1acbfddafe27f4e82b8187163c8ccf333332361b`; ausschließlich abgeleitete Bestellpositionsanzeige, vorhandene View, Regressionen und Nachweise. Keine Bestellmengen-, Lagerbuchungs-, NTG- oder historische Datenänderung. SHA-basierter isolierter Arbeitsstand; GUI und native CI des Kandidaten offen.

## Wareneingangsübersicht: operative Aktionen 19.0.5.178.8
Ausgangs-SHA `f784dc786c54212579fbc39f525a726a1afd3a12`; nur Verknüpfung der Übersicht mit bestehender nativer Buchungsmaske und expliziter Wiederherstellung, Tests und Dokumentation. Keine Änderung der Bestell-/Lagerbuchungslogik, keine Aggregation oder parallele Mengenentwicklung. Native CI und GUI offen.

## Lieferanten-Bestellzeilentext 19.0.5.178.9

Ausgangs-SHA `12eaed5ea53f9ee591197c7807797f249f02491d`; SHA-basierter isolierter Kandidat nur für den neuen Bestellzeilentext, Regressionen, Manifest und Nachweise. Keine Bestellaggregation, keine Änderung historischer Bestellungen, Mengen, Preise, Produktivdaten oder Bestellkopf-Herkunft. Native CI, Odoo.sh und tatsächlicher Lieferantenbeleg bleiben offen. Vor weiterer Änderung HEAD erneut prüfen.

## Teilweise fehlender Wareneingang 19.0.5.178.10
Ausgangs-SHA `ebbd2e6122bab56304d84437fa9a59964b53322b`; SHA-basierter Kandidat nur für Erkennung und explizite Wiederherstellung fehlender einzelner Lieferantenbewegungen bei genau einem kompatiblen offenen Eingang, Tests, View und Dokumentation. Keine Aggregation oder historische Datenänderung. Native CI/GUI offen, vor weiterem Paket HEAD erneut prüfen.

## Rollenprüfung am finalen Buchungspunkt 19.0.5.178.11
Ausgangs-SHA `27e1ff6bb5059124d777e93a7f860e70eab6659f`; SHA-basierter Kandidat nur für die bestehende Wareneingangsrollenprüfung an beiden Buchungsgrenzen, Tests, Manifest und Dokumentation. Keine Aggregation, Mengenänderung, historische Datenänderung oder zweite Entwicklungsautomation. Native CI und Odoo.sh-/GUI-Abnahme offen.

## Geschäftskonditionen beim Zusammenführen 19.0.5.178.12
Ausgangs-SHA `1388aa350af2e05f1a1b9a450b6d5928ac072d68`; SHA-basierter isolierter Kandidat nur für vorhandenen nativen Entwurfs-Merge, zusätzliche Geschäftskonditionen, Regressionen, Manifest und Dokumentation. Keine Aggregation, keine historische oder produktive Datenänderung. Direkter Checkout und Odoo.sh-Zugang nicht erreichbar. Native CI des Kandidaten offen. Vor weiterem Paket HEAD erneut prüfen.


## Lieferantenbeleg und Aggregationsdiagnose 19.0.5.178.13
Ausgangs-SHA `8f7dc9bc9d55cf4fed5f2e6aeb159113235d96b5`; SHA-basierter Kandidat nur für Lieferantenreport, native Render- und 7→3-Diagnose, CI-Prüfer, Manifest und Nachweise. Keine Bestellmengen-, Lager- oder historischen Datenänderungen. Vor weiterem Paket HEAD erneut prüfen. Native CI und Odoo.sh/GUI noch offen.

## QWeb-Einheitenanzeige 19.0.5.178.14
Ausgangs-SHA `652c54c2585d52408c3c6daa7242137f06a51c1d`; isolierter SHA-basierter Kandidat nur für reproduzierten roten QWeb-Renderpfad, Regressionen, Manifest und Nachweise. Kein Merge des bestehenden PR #1, keine Aggregation oder historische Datenänderung. Native CI/GUI offen. Vor weiterer Änderung HEAD erneut prüfen.


11.12.2026, 19.0.5.178.15: Ausgangs-SHA `504b1d3817353d827f7e3745e72671d6caad111b`; isolierter SHA-basierter Arbeitsbaum, ausschließlich operative Liefermengenerfassung, keine Änderung der Aggregations-/Mindestbestandsmodelle oder historischer Buchungen. Kein Merge, keine zusätzliche Automation. Native CI und Odoo.sh-Abnahme noch offen.

## Native CI-Fixture 19.0.5.178.16
Ausgangs-SHA `2bb9c9d343a683be0dabb1d41b6f115f3db02f43`; isolierter SHA-basierter Kandidat nur für den tatsächlich fehlgeschlagenen synthetischen Dreiartikel-Test, Manifest und Nachweise. Keine Änderung produktiver Modelle oder historischer Daten, keine zusätzliche Automation, kein Merge. Vor weiterer Änderung HEAD erneut prüfen. Native CI/GUI offen.

## Überlieferungsbestätigung 19.0.5.178.17
Ausgangs-SHA `f4c1f55e452c28869f666cb45b2ca388b9a05e8e`; SHA-basierter isolierter Kandidat nur für vorhandenen direkten Liefermengendialog, Regressionen und Nachweise. Keine Änderung der Aggregations-/Mindestbestandsmodelle, kein Merge, keine historischen oder Produktivdaten. Vor weiterer Änderung HEAD erneut prüfen; neue native CI/GUI offen.


## Serverseitige Überlieferungsbestätigung 19.0.5.178.18
Ausgangs-SHA `41331e040eb3f3542c4a48054c39b391b7c91f50`; SHA-basierter Kandidat ausschließlich für direkte Liefermengenerfassung, Regressionen und Nachweise. Keine Änderung der Aggregations-/Mindestbestandsmodelle oder historischer Buchungen. Kein Merge oder weiterer Entwicklungsauftrag. Native CI und GUI offen; vor weiteren Arbeiten HEAD erneut prüfen.


## Restwareneingang nach Retoure 19.0.5.178.19
Ausgangs-SHA `1e9e63c8ab6be490956ee9815464835a040593b6`; isolierter SHA-basierter Kandidat nur für vorhandene explizite Recovery-Aktion nach eindeutig abgeglichener abgeschlossener direkter Retoure, Regressionen und Nachweise. Keine Aggregation, automatische Gegenbuchung oder historische Datenänderung; kein Merge/Force-Push/Produktivzugriff. Native CI und Odoo.sh offen. Vor weiterer Änderung HEAD erneut prüfen.

19.0.5.178.20: isolierter Folgekandidat auf `7004b10e7c8bd01d7164db01a8cc4d3a310fa110` ausschließlich für den tatsächlich fehlgeschlagenen bestehenden Scope-Testharness, Manifest und Nachweise. Keine Änderung der operativen Methoden; native CI/GUI offen, vor weiterer Arbeit HEAD prüfen.


## Listenlayout 19.0.5.178.21
SHA-basierter Kandidat auf `099d4949d0d47b7dd12d2794b67bfb569ddcaaad`, nur Übersicht-Views/CSS, Regressionen und Nachweise. Keine Änderung der Preis-, Bestell- oder Lagerlogik; keine weitere Automation. Native CI/GUI offen; vor weiteren Arbeiten HEAD prüfen.


## Offener Wareneingangsdialog 19.0.5.178.22
Isolierter Kandidat auf `db7d65a212208c60d965c23b424e9f198af44ad7`, nur bestehender Liefermengendialog, Einstieg, Regressionen und Nachweise. Keine Änderung der Mengenaggregation, Mindestbestandslogik oder historischer Buchungen. Kein Merge; vor weiterer Arbeit HEAD prüfen. [Paketnachweis](RECEIPT_OPEN_ENTRY_19.0.5.178.22.md).

## Direkte Bestellfreigabe 19.0.5.178.23
Ausgangs-SHA 542529a2748864a3c0ee1e08f6972ca03b65952d. Abgegrenztes Paket bestehende native Freigabe, beide geerbten UI-Views, Regressionen und Dokumentation; keine Mengenaggregation, Materialverwendungs- oder historische Datenänderung. Keine parallele aktive Entwicklungsautomation festgestellt. Direkter Git-/Odoo.sh-Zugang blockiert; GitHub-API verfügbar. [Nachweis](DIRECT_PURCHASE_APPROVAL_19.0.5.178.23.md).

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

Paket 178.34 auf bedf090dfbf5d688341a4743ee99add65615b2cb: NTG-Preisberechnung, Vorschau, Schutz historischer Preisbindung und Regressionen; keine Bestell-/Lageränderung. [Nachweis](NTG_PRICE_FACTOR_19.0.5.178.34.md).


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

### 13.12.2026 – 19.0.5.178.72: Deterministische technische Matrix-Auswahl

Ausgang 178.71 (ae2fcd576cec7a717999c7f880450f6d3ce283c8): Schnelltests 49111586946 erfolgreich (965/968 Python, 3 übersprungen; 75 JS); native Integration 49111586937 fehlgeschlagen (gelesener Job 151072374039: 1 failed, 0 error(s) of 344 tests). Der neue Matrix-Test verglich dieselbe ID-Menge in unterschiedlicher Reihenfolge. Gemeinsamer Action-Builder liefert nun sortierte IDs ohne Änderung der Auswahlmenge oder Rechte. Native Regression prüft die tatsächliche Domain und umgekehrte Reihenfolge; Mengen-/EK-/Audit-/Baseline-Prüfungen unverändert. Fünf isolierte Methodenkörperprüfungen erfolgreich (zuvor sechs fehlerhafte Assertions/Subtests). Neue CI und Odoo.sh/GUI noch offen; keine Änderungen an Buchungen oder Produktivdaten. [Nachweis](NATIVE_MATRIX_TECHNICAL_SCOPE_19.0.5.178.72.md).


### 13.12.2026 – 19.0.5.178.77: unabhängiger Wareneingangsabgleich auch bei gleicher Einheit

Ausgang 178.76 (`9eadb653c229a0b03e101a3fbaf4ff1969a70a2e`): GitHub-Schnelltests 49143155984 und Community 49143155976 success; 994/997 isolierte Python-Prüfungen (3 übersprungen), 347 native Tests, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate Aggregationsprobe weiterhin 7 statt 3. Die operative direkte Liefermengenerfassung prüft bei identischer Bestell- und Lagereinheit jetzt ebenfalls die tatsächlich abgeschlossenen zählenden Lagerbewegungen statt die gerundete Empfangsanzeige mit sich selbst abzugleichen. Falsche Artikel und nicht endliche/negative Bewegungsmengen werden abgewiesen. Neun lokale isolierte Methodenkörperprüfungen erfolgreich (Ausgang: neun fehlgeschlagene Assertions/Subtests). Native Regression mit echter Teil-/Restbuchung und Fehler-Injektion in den lesenden Bewegungsresolver erweitert; Kandidaten-CI, Odoo.sh und GUI offen. Keine historische oder produktive Datenänderung; keine operative Bestellaggregation. [Nachweis](NATIVE_RECEIPT_EXACT_HISTORY_19.0.5.178.77.md).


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


### 14.12.2026 – 19.0.5.178.99: native Entwurfszusammenführung ohne unbeabsichtigte Neuberechnung

Ausgang `c35ae727770a969c875bd8c6f31a5b6501d76a6e`: Schnelltests success, Community failure (49340234285, Job 151833164291; 0 failed, 1 error of 365). Freie Lagerzeile scheitert an Konditionsvergleich beim Wechsel des Bestellkopfs. Kandidat nutzt die native Odoo-19-Berechnungsgrenze nur für die private Relokation; vollständiger Vergleich und Rollback bleiben erhalten. 12 isolierte Relokationsprüfungen plus 4 gezielte Modelldoppelprüfungen bestanden; nativen End-to-End-Test präzisiert, Kandidaten-CI und Odoo.sh/GUI offen. Keine historische oder produktive Änderung, keine operative Projektaggregation. [Nachweis](NATIVE_FREE_STOCK_RELOCATION_RECOMPUTE_19.0.5.178.99.md).


### 14.12.2026 – 19.0.5.178.100: NTG-Nichtabrechnung und Rechnungsassistent

Ausgang `671ffe7e15590b1c91c484f49f6d0c8d160367fb`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS). Separate native Aggregationsprobe erreicht den E2E-Lager-/Rechnungsweg, scheitert weiter mit 7 statt 3. Abweichende bzw. nur einseitig entfernte physische NTG-Einzelstücklistenzeilen halten die kaufmännische Klärung offen; bestehende Entscheidungen bleiben nur bei übereinstimmendem Umfang wirksam. Nativer Rechnungsassistent warnt vor technischen Entwürfen bzw. offener Nachtragsabrechnung, zulässige Teil-/Abschlagsentwürfe unverändert. Neun lokale isolierte Kandidatenprüfungen erfolgreich, zwei native Methoden erweitert; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung, keine operative Projektaggregation oder vollständige revisionsübergreifende Abrechnung. [Nachweis](NATIVE_PURCHASE_NTG_SCOPE_WARNING_19.0.5.178.100.md).


### 14.12.2026 – 19.0.5.178.101: Rechnungsassistent mit expliziter Vertriebssicht

Ausgang `659f08331835fc247a64e5c6b3df8cb1617b8948`: Schnelltests 49366402691 success, Community 49366402678 failure (Job 151927141203, 0 failed, 1 error of 365). Tatsächlicher Fehler: AccountTestInvoicingCommon-Benutzer hat keine native Create-ACL für sale.advance.payment.inv; neue Warnungsregression brach vor fachlicher Prüfung ab. Odoo-19-Quellcode bestätigt Wizard-ACL für sales_team.group_sale_salesman und nativen Footer create_invoices. Neuer synthetischer Vertriebsbenutzer für die Wizardprüfung, unveränderte Buchungsrolle; keine ACL-Erweiterung. In technischen NTG-Entwürfen wird der native Erstellungsbutton zusätzlich zur bestehenden serverseitigen Sperre ausgeblendet; bestehende Unsichtbarkeitsregeln bleiben additiv, offene NTG am Original sperren nicht die Entwurfserstellung. Native Regression prüft die effektive View und direkte reguläre/fixe/prozentuale Rechnungsaktionen auf dem technischen Entwurf ohne neue Zeilen oder Rechnungen. Lokal: Syntax des geänderten Testausschnitts und 8 isolierte Sichtbarkeitsfälle + 2 Abbrechen-Prüfungen mit synthetischem XML erfolgreich, keine Odoo-View-Engine. Neue CI und GUI/Odoo.sh noch offen. Keine historische oder produktive Datenänderung, keine operative Projektaggregation oder vollständige revisionsübergreifende Abrechnung. [Nachweis](NATIVE_NTG_INVOICE_WIZARD_ROLE_19.0.5.178.101.md).


### 14.12.2026 – 19.0.5.178.102: Konditionsschutz bei Projekt-Bestellentwurfszusammenführung

Ausgang `07d7a55ddbe45693b1b465eff06ff9227d3a89d2`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests; 5 PostgreSQL-Prüfungen; 2 Mindestbestandsproben PASS). Separate native Aggregationsprobe weiterhin 7 statt 3. Der operative Zusammenführungsweg schützt jetzt auch Nicht-Lagerzusatzzeilen vor nativer Neuberechnung und vor Änderung der Bedarfsidentität. 7 isolierte Adaptertests bestanden; zwei bestehende native Regressionen erweitert; Kandidaten-CI und Odoo.sh/GUI noch offen. Keine historische oder produktive Änderung und keine native Mehrfachaggregation. [Nachweis](NATIVE_PROJECT_DRAFT_RELOCATION_19.0.5.178.102.md).


### 14.12.2026 – 19.0.5.178.104: Transaktionsschutz nativer Bedarfsidentitäten

Ausgang `b1f113ede84baa676a2ac09baac1d01e089f5604`: Schnelltests und reguläre Community-Integration success (365 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsprobe weiterhin 7 statt 3. Native Positionsanlage sperrt die gemeinsame Bedarfsidentität vor der Duplikatprüfung auch bei unterschiedlichen RFQ-Köpfen; konfliktbehaftete oder fehlende Bedarfe werden abgewiesen. Acht neue und 14 bestehende isolierte Regressionen bestanden; native Kandidaten-CI, echte Paralleltransaktionen und Enterprise/GUI offen. Keine historische oder produktive Änderung, keine native Mehrfachaggregation. [Nachweis](NATIVE_REQUIREMENT_ROW_LOCK_19.0.5.178.104.md).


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

### 15.12.2026 – 19.0.5.178.118: Lieferentwurf direkt aus Projektliste und native Druckregression

Basis `d7206a5950853d399e6eca8d512c2225ce7fd909`: Schnelltests 49526323382 success (1269 bestanden, 6 übersprungen), Community 49526323369 failure (1 Error von 374, KeyError report_name beim nativen Layout-Konfigurator). Der Standard-Druckdialog bleibt erhalten; native Regression prüft beide Aktionspfade und QWeb-HTML. Kompakte Listenaktion und rollenabhängige Sichtbarkeit in Liste/Formular, zwei lokale fragmentbasierte Prüfungen bestanden. Kandidaten-CI, PDF/GUI und tatsächliche Auslieferung bleiben offen. [Nachweis](CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).


### 15.12.2026 – 19.0.5.178.119: Liefersperre bei ungeklärter nativer Kundenhistorie

Basis `104d3d0e3b9352235681598d70e519f371d81eee`: Schnelltests [49533742562](https://github.com/spreyer-prog/sab-p/actions/runs/49533742562) success (1271 bestanden, 6 übersprungen), Community [49533742543](https://github.com/spreyer-prog/sab-p/actions/runs/49533742543) success (374 native Tests ohne Failures/Errors einschließlich Lieferentwurf, QWeb-HTML und Storno, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben PASS). Separater Aggregationsbefund weiterhin KNOWN_FAIL_7_INSTEAD_OF_3. Native, nicht stornierte Kundenbewegungen ohne Verteileridentität werden über Firmen-/Auftragsbezug (exakte Herkunft bzw. vorhandene native Verkaufsreferenzen) vor Entwurfserstellung geprüft. Übersicht zeigt Prüfhinweis, keine auswählbare Menge; serverseitiger erneuter Check auch bei altem Dialog. Keine automatische historische Zuordnung, kein Buchen oder Verändern bestehender Bewegungen. Zwei lokale isolierte Tests des neuen Helfers (optionale sale_stock-Felder, Domainumfang, kein Auftrag) erfolgreich; echte native Regression mit fremdem bzw. passendem Ursprung und Storno ergänzt. Kandidaten-CI noch offen. Das Fehlen solcher Treffer beweist keine vollständige historische Liefermenge; nicht referenzierte Altlieferungen und zeitgleiche native Fremdprozesse bleiben gesondert zu prüfen. Auslieferungsbuchung weiterhin gesperrt. Kein lokaler vollständiger Checkout/Odoo; GitHub-API verfügbar, DNS github.com/www.odoo.sh fehlgeschlagen, Chromium nach 12 Sekunden ohne DOM beendet; keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs. GUI/PDF/Bestands-/Retourenabnahme offen. Keine Produktivdaten, kein Merge. [Details](CABINET_DELIVERY_DRAFT_19.0.5.178.115.md).


### 15.12.2026 – 19.0.5.178.120: erneute Prüfung bestehender Lieferentwürfe vor Druck

Basis `e52f3d13821e907d387e633d8aedb034c3401f5f`: Schnelltests [49543912254](https://github.com/spreyer-prog/sab-p/actions/runs/49543912254) success (1273 bestanden, 6 übersprungen), Community [49543912341](https://github.com/spreyer-prog/sab-p/actions/runs/49543912341) success (374 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsproben). Separate native Aggregationsdiagnose KNOWN_FAIL_7_INSTEAD_OF_3. Bestehende Lieferentwürfe wurden bisher lediglich auf Entwurfsstatus geprüft und konnten nach einer Änderung der Freigabe, Lieferadresse, Fertigproduktkennzeichnung oder ungeklärter nativer Kundenbewegung weiter gedruckt werden. Der neue gemeinsame, lesende Prüfpfad kontrolliert vor Druck Auftrag, Firma, Lieferadresse, Freigabeumfang, eindeutige Bewegungen, Produkt/Einh., Mengen und zugeordnete bzw. unklare native Historie. Direkter QWeb-Aufruf rendert bei einem Prüfhinweis ausschließlich einen Sperrhinweis ohne Lieferscheinpositionen. Native Regression erweitert: geändertes Fertigprodukt und neu hinzugekommene unklare Kundenhistorie, Druck und direkter HTML-Aufruf, erneute Freigabe nach Auflösung des Konflikts. Neun lokale isolierte Prüfungen des Kandidatenmethodenrumpfs bestanden; vier alte Druckguard-Verhaltensfälle mit Testdoppeln reproduziert. Syntaxprüfung der lokal rekonstruierten Fragmente bestanden; vollständiger Checkout/Odoo fehlen. Kandidaten-CI, PDF/GUI und tatsächliche Auslieferungsbuchung bleiben offen. Kein historischer Eingriff, keine Produktivdaten. GitHub-API verfügbar, direkte DNS-Auflösung github.com/www.odoo.sh fehlgeschlagen, Chromium nach 12 Sekunden ohne DOM beendet, keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs. PR #1 unangetastet. Keine vollständige Abnahme.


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

### 16.12.2026 – 19.0.5.178.138: atomare direkte Bestellvorschlagserzeugung
Ausgang `b1275babff271ab88b18f90bd9fba9de45b97cde`: Schnelltests [49737770895](https://github.com/spreyer-prog/sab-p/actions/runs/49737770895) success (1384 Tests, 6 übersprungen), JS success; kein Community-Lauf für den reinen Testkorrektur-SHA. Direkte native Mehrlieferanten-Erzeugung jetzt mit eigenem Savepoint für Validierung, Mindestbestandsplanung, Lieferantensynchronisierung und alle Bestellungen. Fünf isolierte Methodenkörperprüfungen erfolgreich (Ausgang drei Failures); native Fehler-Injektionsregression ergänzt, noch nicht ausgeführt. Kein vollständiger Checkout oder Odoo-Laufzeit, Git-/Odoo.sh-DNS fehlgeschlagen; kein authentifizierter Browser/Enterprise-Logs. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. Aggregation 7→3 und Revisionsabrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_PURCHASE_BATCH_ATOMICITY_19.0.5.178.138.md).


### 16.12.2026 – 19.0.5.178.141: beidseitige Bedarfsidentität bei Wareneingang
Ausgang `37f8861a65074c743f76bda105676507de03e262`: Schnelltests [49768009037](https://github.com/spreyer-prog/sab-p/actions/runs/49768009037) und Community [49768008982](https://github.com/spreyer-prog/sab-p/actions/runs/49768008982) completed/success; gelesene Logs: 1399 isolierte Python-Prüfungen einschließlich 6 übersprungener Tests, JavaScript success, 385 native Tests, fünf PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Separate Aggregationsdiagnose weiterhin KNOWN_FAIL_7_INSTEAD_OF_3, kein fachlicher Erfolg. Die bestehende operative direkte Wareneingangsprüfung verwendet nun dieselbe beidseitige Bestell-/Bedarfsidentitätsprüfung wie die Freigabe und prüft zusätzlich die Stücklistenherkunft. Ein fehlender Vorwärtslink bei noch bestehendem Rückwärtslink darf nicht als freie Lagermenge gebucht werden; doppelte Vorwärts-/Rückwärtszuordnungen werden abgewiesen. Acht lokale isolierte Prüfungen am rekonstruierten Methodenkörper bestanden (Ausgang fünf Failures, davon vier fehlende fachliche Sperren); native Regression für Öffnen, Sammelbuchung und native Validierung erweitert, noch nicht in Odoo ausgeführt. Git-/Odoo.sh-DNS fehlgeschlagen, Chromium nach 12 Sekunden ohne DOM, kein lokales Odoo, kein authentifizierter Browser/Build/Enterprise-Logs. Keine historische oder produktive Datenänderung, kein Merge/Force-Push. Projektaggregation und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/RECEIPT_RECIPROCAL_LINKS_19.0.5.178.141.md).

### 16.12.2026 – Projektübergreifende Aggregationsabnahme (Testpaket, Modul 19.0.5.178.141)
Ausgang `ca2b2d05a153a13f31a0b24a80678aec38a9c650`: Schnelltests 49779659290 und Community 49779659192 success, tatsächliche Logs 1407 Python-Tests (6 übersprungen), 385 native Odoo-Tests, 5 PostgreSQL-Tests, 2 Mindestbestandsproben PASS. Separate 7→3-Diagnose weiterhin KNOWN_FAIL. Die Mindestbestands-Testhelfer prüfen jetzt native Mengen je tatsächlicher Bedarfszuordnung statt zwingend je separater Bestellzeile; bestehende Sollmengen, Einzelzuordnung und Kostenbasis bleiben geschützt. Zusätzliche reguläre Preis-Trennungsregression und unabhängige native projektübergreifende 2→1-Probe mit Teil-/Restlieferung, 6/4 Projektreservierungen und 5 freier Lagermenge. 10 lokale isolierte Logprüfertests erfolgreich; neue native Ausführung offen. Kein operativer Modellcode geändert, keine Aggregation umgesetzt, kein authentifizierter Odoo.sh-Zugang. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_CROSS_PROJECT_AGGREGATION_GATE_2026-12-16.md).

### 16.12.2026 – Verbindlicher Materialdialog statt nativer Katalog-Umgehung (19.0.5.178.144)
Ausgang `37c983e96dc26f07492402d890fd51de8bfc862e`: Schnelltests [49811458568](https://github.com/spreyer-prog/sab-p/actions/runs/49811458568) und Community [49811458584](https://github.com/spreyer-prog/sab-p/actions/runs/49811458584) completed/success; gelesene Logs: 1.419 isolierte Python-Prüfungen einschließlich 6 übersprungener, JavaScript success, 387 native Odoo-Tests, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS. Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Die nativen Produkt-/Katalogkontrollen ließen trotz bestehendem expliziten Materialdialog unklassifizierte Entwurfszeilen zu. Odoo-19-Listenparser und Katalogmethoden geprüft: jetzt in SAB-P-Bestellungen beide generischen Produktzugänge ausblenden, direkt in der Positionsliste Artikel ergänzen mit dem bestehenden rollen- und statusgeprüften Dialog (Verwendung bewusst leer), Katalogaktion umleiten und veraltete Katalog-Mengenänderungen serverseitig abweisen. Normale native Bestellungen sowie Abschnitt/Notiz unverändert; keine pauschale zweite Freigabe. Sechs lokale isolierte Methodenkörper-/XML-Prüfungen bestanden; native Regression für reale Aktionen, unveränderte Bestellzeilen, kompilierte View und normale native Bestellung ergänzt. Kandidaten-CI und GUI/Enterprise noch nicht nachgewiesen. Direkter Git-/Odoo.sh-DNS fehlgeschlagen, Chromium nach 15 Sekunden ohne DOM, kein lokales Odoo/PostgreSQL, kein authentifizierter Browser/Build/Enterprise-Logs. Keine Änderung historischer/produktiver Daten. Projektübergreifende Mehrfachallokation und revisionsübergreifende Abrechnung bleiben offen. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_MATERIAL_ENTRY_19.0.5.178.144.md).


### 16.12.2026 – Gegenseitige Bestellzuordnung in Materialanzeigen (19.0.5.178.145)
Ausgang `27de090147f3dc7ff5e078870896f059d264beba`: Schnelltests [49824743788](https://github.com/spreyer-prog/sab-p/actions/runs/49824743788) und Community [49824743843](https://github.com/spreyer-prog/sab-p/actions/runs/49824743843) completed/success; gelesene Logs: 1.425 Python-Tests einschließlich 6 übersprungener, JavaScript-Job success, 388 native Odoo-Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsprüfungen erfolgreich. Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Die bisherige operative Identitätsprüfung bei Freigabe und Wareneingang war in der Bedarfsanzeige, Projektfortschrittsberechnung und Gesamtmaterialmatrix nicht vollständig eingebunden. Dieselbe bestehende beidseitige Prüfung wird nun auch dort aufgerufen: keine scheinbar verlässliche Bestell-/Empfangsmenge oder Bestellreferenz bei zusätzlichem Rücklink oder doppeltem aktiven Vorwärtslink; andere gültige Matrixreferenzen bleiben sichtbar. Kein automatischer Reparaturversuch, keine Lager-/Buchungsänderung. Acht lokale isolierte Prüfungen zweier Kandidaten-Methodenkörper mit echter vorhandener Identitätslogik bestanden (fünf Fehler beim Vergleich ohne neue Aufrufe); kein lokales Odoo. Bestehende native Regressionen für synthetische Zusatz-/Doppellinks um die drei Anzeigepfade erweitert; neue vollständige CI und Enterprise/GUI noch offen. Chromium tatsächlich gesteuert, Navigation ERR_BLOCKED_BY_ADMINISTRATOR; Git-/Odoo.sh-DNS fehlgeschlagen, keine authentifizierte Sitzung/Build-ID/Enterprise-Logs. Die operative Mehrfachallokation ist weiterhin nicht implementiert; diese Korrektur nutzt die bestehende Zuordnungsregel und ist kein Aggregationsnachweis. [Paketnachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/NATIVE_MATERIAL_DISPLAY_IDENTITY_19.0.5.178.145.md).


### 16.12.2026 – 19.0.5.178.146: Matrix-Fixierung nach verfügbarer Breite

Ausgang `d353189228e22dde636b942d7dae61cc2017b956`: Schnelltests 49839277167 und Community 49839277306 success; 1429 Python-Tests inklusive 6 übersprungener Browsertests, 388 native Tests, 5 PostgreSQL-Tests, beide Mindestbestandsproben PASS. Aggregation weiterhin 7 statt 3 und 2 statt 1. Matrix-Spalten werden bei tatsächlich verfügbarer Breite bis 600 px nicht fixiert, auch bei breitem Desktopfenster mit Sidebar. Neue isolierte Chromium-Regression: Ausgang drei Subtestfehler, Kandidat fünf Layoutfälle einschließlich Resize und synthetischem UV3-Linkklick bestanden. Bestehende CI installiert Chromium/Playwright verpflichtend; neue CI und Enterprise/GUI offen. Kein historischer oder produktiver Datenzugriff. [Nachweis](https://github.com/spreyer-prog/sab-p/blob/agent/leitfaden-gesamtstand/docs/MATRIX_CONTAINER_LAYOUT_19.0.5.178.146.md).
