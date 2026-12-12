# Odoo.sh-Buildstatus und GitHub-CI – SAB-P Suite

## Native Bestellvorschläge – Firmenabgrenzung 19.0.5.177.2 – 10.12.2026

Ausgangs-SHA `ad1ddf4458c8ca708ac877e446a22cb887849ed3`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48490311098) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48490311177) abgeschlossen/success. Gelesene Joblogs: 502 isolierte Python-Tests, 256 reguläre Odoo-Tests (alle 256 Zielmethoden gestartet, 0 Failures/Errors), fünf PostgreSQL-Paralleltests erfolgreich. Die getrennte Odoo-Probe bleibt bei 2 Failures, 0 Errors (zweimal 20 statt 15). Sechs neue isolierte Prüfungen des Firmenpreflight-Methodenkörpers lokal erfolgreich, Syntax des Methodenkörpers und neuer Tests geprüft. Zwei native Regressionen ergänzt, noch nicht in Odoo ausgeführt. Odoo.sh-Browser nicht verfügbar; DNS-Auflösung von www.odoo.sh fehlgeschlagen. Keine lokale Odoo-/PostgreSQL-Laufzeit. Keine Änderung der Bestell-/Lagerhistorie oder Mengenlogik. [Paketnachweis](NATIVE_PURCHASE_COMPANY_SCOPE_19.0.5.177.2.md).

## Projektzuordnung mehrerer Bewegungen 19.0.5.177.1 – 10.12.2026

Ausgangs-SHA `516190512c1b4328bdfc77a0b5661c341632d3c6`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48483110459) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48483110493) abgeschlossen/success. Logs: 496 Python-Tests, 254 reguläre Odoo-Tests, 5 PostgreSQL-Tests bestanden. Separater Odoo-Probelauf: **2 Failures, 0 Errors**, beide Sollfälle 20 statt 15. Keine fachliche Mindestbestandsabnahme. Sechs neue isolierte Prüfungen des Projektzuordnungs-Methodenkörpers lokal erfolgreich; zwei echte Odoo-Regressionen vorbereitet. Kein neuer Laufzeitnachweis vor Veröffentlichung. Kein Odoo.sh-Browser, direkter DNS-Fehler. Keine Änderung der Bestell-/Lagerhistorie. [Paketnachweis](RECEIPT_ASSIGNMENT_MULTI_MOVE_19.0.5.177.1.md).

## Operative Mindestbestands-Prüfung (Testpaket, Modulversion 19.0.5.177.0) – 10.12.2026

Ausgangs-SHA `2c49eac021d03e95888c192134f48e311d367a2b` erneut remote geprüft.
GitHub [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48477840237)
und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48477840283)
abgeschlossen/success. Gelesene Joblogs bestätigen 489 isolierte Python-Tests,
248 echte Community-Tests (alle 248 Zielmethoden gestartet; 0 Failures/Errors),
darunter neun neue Historienadaptertests, und fünf PostgreSQL-Paralleltests.
JavaScript-Job erfolgreich. Kein GitHub-Odoo.sh-Commitstatus zur Ausgangs-SHA.
Der automatisierte Lauf besitzt keinen authentifizierten Odoo.sh-Browser; der
direkte Netzwerkversuch endet mit DNS-Fehler. Kein lokaler Odoo-/PostgreSQL-Runtime
vorhanden. Odoo.sh-Build 43715512 / 524 Tests betrifft die ältere SHA der Version
176, nicht diese Ausgangsbasis. Keine Änderung operativer Bestellmengen.

Neue echte Odoo-Testfälle auf synthetischen Projekten: reguläre Bestellungen
ohne Auffüllung, einmal explizit gewählte Auffüllung, manuelle Menge/Nullauswahl
und wiederholte Bestellung; jeweils native RFQ und geschützte Angebots-/Technikbasis.
Zusätzlich zwei separat getaggte strikte Solltests für doppelt angewählte
Mindestbestandsauffüllung im Batch und in aufeinanderfolgenden nativen RFQs.
Beide erwarten exakt 15 statt 20 Stück. Diese beiden Fälle sind NICHT Teil der
normalen grünen Integrationszählung und liefern einen ausdrücklich getrennten
Befund. Lokale Python-Syntaxprüfung der drei neuen Dateien und sieben isolierte
Logklassifikator-Tests erfolgreich, Git-Blob-Identität bestätigt. Echte neue
Odoo-Ergebnisse sind erst nach Veröffentlichung verfügbar. Kein Geschäftsmodell,
keine Datenmigration, keine Modulversion geändert. Siehe
[Prüfpaket](MINIMUM_STOCK_SHARED_OPERATIONAL_TESTS_2026-12-10.md).

## Nativer Bestellpositionsabgleich 19.0.5.177.0 – 10.12.2026

Veröffentlichungsbasis ist `e568fba2b9a6189dfa2d5cd24c2b919acf111938`
(`19.0.5.176.0`). Der parallel bearbeitete operative Einheitenfix wurde zuerst
abgeschlossen, vollständig geprüft und in einen neuen isolierten Checkout
übernommen. Kein fremder Arbeitsstand wurde überschrieben.

**Nachweis der Basis 176:** GitHub
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48476314170)
und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48476314178)
sind erfolgreich. Im authentifizierten Odoo.sh-Browser wurde über die aktuelle
Projektübersicht Entwicklungsbuild **43715512** ausdrücklich dieser SHA
zugeordnet. Die Oberfläche zeigt **Warning**; das direkt gelesene `install.log`
meldet am 10.12.2026 um **06:03:41 Uhr MEZ**
**0 failed, 0 error(s) of 524 tests**. Alle sechs neuen Einheitenregressionen
wurden gestartet. Im gelesenen Installationslog keine ERROR-/CRITICAL-Zeile;
Warnungen betreffen private Modelle ohne öffentliche ACL und Übersetzungskontext.
Das gelesene Serverprotokoll bis **06:04:25 Uhr MEZ** enthält keine WARNING-/
ERROR-/CRITICAL-Zeile. Zunächst unbrauchbare ältere Buildlinks waren kein
genereller Zugangsblocker; die aktuelle Projektübersicht ermöglichte die Prüfung.

**Lokaler Nachweis des Pakets 177 vor Veröffentlichung:**

- 489 isolierte Python-Tests erfolgreich, darunter 25 neue Adapterprüfungen.
- 338 Python-Dateien, 139 XML-Dateien und 130 Manifest-Datenverweise geprüft.
- Eigene synthetische Odoo-19-Community-Datenbank erfolgreich mit `-u sab_project`
  aktualisiert: **248 Tests in 24 Klassen, 0 Failures, 0 Errors**, Exitcode 0.
- Der unabhängige Logprüfer bestätigt alle 248 erwarteten Methodenstarts und
  endet mit Exitcode 0. Darunter sind alle neun neuen nativen Adapterregressionen.
- Installierte Modulversion ausdrücklich lesend bestätigt: `19.0.5.177.0`,
  Status `installed`. Alle 497 Addondateien während des Laufs unverändert.
- Erfolgreicher Upgradeabschluss am 10.12.2026 um **06:06:12 Uhr MEZ**;
  keine ERROR-/CRITICAL-Zeile in diesem Lauf. Eigene PostgreSQL-Instanz beendet,
  Test-HTTP nur lokal, Cron deaktiviert und SMTP auf lokalen Testport begrenzt.

Die erstmalige Anlage der separaten lokalen Testdatenbank meldete zuvor eine
fehlende `pg_trgm`-Erweiterung; ein erster Full-Upgrade-Start endete bereits
vor den Tests an einem falschen Runner-Parameter. Beide Vorgänge sind keine
erfolgreichen Upgrade-Nachweise. Nach Korrektur ausschließlich des separaten
Runners lieferte der hier berichtete vollständige Lauf das obige Ergebnis.

Der neue Adapter ist noch nicht operativ aufgerufen. Gemeinsame Sperrung,
Bedarfs-/Reservierungszuordnung und Mindestbestandsauffüllung bleiben offen.
Die lokale Upgradeprüfung und der Odoo.sh-Nachweis der Basis 176 ersetzen keine
GitHub-/Odoo.sh-Prüfung des neuen Paketcommits. Diese kann erst nach dessen
Veröffentlichung erfolgen; die Ergebnisse sind SHA-bezogen zu berichten und
mit dem nächsten gebündelten Paket zu dokumentieren. Keine zusätzliche
Buildauslösung nur zur nachträglichen Statuspflege.

Details: [Nativer Bestellpositionsabgleich](MINIMUM_STOCK_BOUND_RECEIPT_ADAPTER_19.0.5.177.0.md).

## Operative Lageranbindung 19.0.5.176.0 – 10.12.2026

Ausgangs-SHA `6197ec69122927f734a97e4c37b59025e09b0073` ist erneut geprüft.
GitHub [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48468721872)
und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48468721870)
sind erfolgreich: 464 isolierte Python-Tests, 65 JavaScript-Prüfungen,
230 Community-Tests und 5 PostgreSQL-Paralleltests.

Odoo.sh ist im interaktiven Chat tatsächlich zugänglich. Entwicklungsbuild
**43713455** auf genau dieser SHA zeigt **Warning**; das direkt gelesene
`install.log` meldet **0 failed, 0 error(s) of 518 tests**. Das gelesene
Serverprotokoll bis 10.12.2026 05:55:34 Uhr MEZ enthält keine WARNING-/ERROR-/
CRITICAL-Zeile. Installationswarnungen zu Übersetzung und privaten Modellen
ohne öffentliche ACL bleiben getrennt dokumentiert und sind keine Erlaubnis,
deren Berechtigungen zu erweitern.

Die sechs neuen Regressionen scheitern gegen Version 175 tatsächlich mit sechs
Failures ohne Setup-Errors. Der korrigierte Stand besteht zunächst **28 echte
Odoo-Tests**, einschließlich aller sechs neuen Fälle. Python-/XML-Syntax,
Manifest-Verweise, 464 isolierte Python-Tests und 65 JavaScript-Prüfungen sind
erfolgreich. Die anschließende vollständige Community-Auswahl ist ebenfalls
erfolgreich: **239 Tests in 23 Klassen, 0 Failures, 0 Errors**, Exit 0.
Der unabhängige Vollständigkeitsprüfer bestätigt alle 239 erwarteten Starts.
Die eigene synthetische Datenbank wurde auf Version `19.0.5.176.0` aktualisiert;
Testquellen unverändert, PostgreSQL danach sauber beendet. Dieser lokale
Nachweis ersetzt weder die neue GitHub-Ausführung noch den neuen Odoo.sh-Build.

Die neue stündliche Automation hat einen echten Zeitlauf abgeschlossen. Dieser
hatte GitHub-Zugriff, aber **keinen nutzbaren authentifizierten Odoo.sh-Browser**.
Die Browsersitzung dieses Chats wird nicht als automatisch vererbbar behauptet.
Der automatisierte Lauf hat keine Repositoryänderung vorgenommen; sein
unabhängiger Mindestbestands-Reproduktionstest überschneidet sich nicht mit
diesem Umrechnungspaket.

Details, reproduzierbare Fälle und historische Abnahmegrenzen:
[Operative Lageranbindung](STOCK_UOM_BRIDGE_19.0.5.176.0.md). Neue GitHub- und
Odoo.sh-Ergebnisse sind erst nach Veröffentlichung anhand der neuen SHA möglich.

## Sofortige Lieferantenauswahl 19.0.5.161.0 – 09.12.2026

Ausgangs-HEAD: `5647cbeb06055fb6e95395f8f8b220d816f74120`
(`19.0.5.160.0`). Die drei unabhängigen Mindestbestandspakete seit `95697df7`
wurden vor Beginn gelesen und vollständig erhalten. Beide GitHub-Läufe der
Ausgangs-SHA sind erfolgreich:
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48297981495),
[Community](https://github.com/spreyer-prog/sab-p/actions/runs/48297981688).

Odoo.sh wurde direkt authentifiziert geprüft: Entwicklungsbuild **43649746**
gehört zu `5647cbeb`, Oberfläche **Test: Warning**. Das direkt gelesene
`install.log` meldet am 09.12.2026 um **13:08:15 Uhr MEZ**
**0 failed, 0 error(s) of 514 tests**. Dies ist ein Nachweis der Ausgangs-SHA,
nicht der nachfolgenden UI-Ergänzung und keine pauschale Produktivabnahme.

Das neue Paket öffnet die native Lieferantenliste ohne zusätzlichen Klick
auf eine Tabellenzelle. Lokal bestanden **364 isolierte Python-Tests** und
**65 JavaScript-Prüfungen** (8 Entwurfs-, 32 Positionsdialog-, 7 Schrankrenderer-
und 18 neue Lieferantenauswahlprüfungen). Alle **306 Python-Dateien**, **139 XML-
Dateien**, die neue JavaScript-Syntax und alle Manifest-Verweise sind geprüft.
Die JavaScript-Tests verwenden Framework-/Service-Stubs und sind kein Browsernachweis.

Der gezielte echte Community-Lauf auf der eigenen synthetischen Testdatenbank
aktualisierte das Modul von `19.0.5.157.1` auf `19.0.5.161.0`. Das Log meldet
am 09.12.2026 um **14:09:09 Uhr MEZ** **0 failed, 0 error(s) of 25 tests**.
Die vollständige Klasse `TestMaterialSupplierSelection` wurde ausgeführt,
einschließlich reiner Einkaufsrechte, Abbruch, veralteter Dialoge, Firmen- und
Einheitengrenzen sowie unveränderlicher Angebots-/Technikbasis.

Odoo und Vollständigkeitsprüfer endeten jeweils mit Exit 0; keine ERROR-/CRITICAL-
Zeile. Die bestehende Warnung zur bewusst fehlenden öffentlichen ACL des privaten
Versandaufnahmemodells bleibt erhalten. Der anschließende echte Odoo-Assetcheck
fand die neue Datei genau einmal in beiden Backend-Bundles; die gespeicherte
Wizardansicht besitzt den passenden `js_class`. Odoo kompilierte das vollständige
JavaScript-Bundle einschließlich neuem Modul und Registry-Eintrag ohne Fehler.
Alle 465 Addon-Quelldateien blieben während des Laufs unverändert; die eigene
PostgreSQL-Instanz wurde sauber beendet. Dieser Nachweis gilt für die lokale
Community-Laufzeit und behauptet noch keine sichtbare Browserinteraktion.

Die neue SHA erhält erst nach der Veröffentlichung eigene GitHub-/Odoo.sh-
Ergebnisse. Die sichtbare Lieferantenauswahl einschließlich Abbruch,
Folgeartikel und Kostenvergleich ist anschließend im Entwicklungsbrowser
an ausschließlich eigenen synthetischen Testdaten zu prüfen.

## Hinweisbox, sicherer Modulupdate-Pfad und gezieltes Testlogging 19.0.5.157.1 – 09.12.2026

Das Funktionspaket `a37c09e804c985fab05918e5fc4679806cd04487`
(`19.0.5.157.0`) ist in beiden GitHub-Läufen erfolgreich:
[Schnelltests: 330 Python-Tests und 47 JavaScript-Prüfungen](https://github.com/spreyer-prog/sab-p/actions/runs/48266052812),
[Community: 0 Fehler, alle 219 Zielmethoden ausgeführt](https://github.com/spreyer-prog/sab-p/actions/runs/48266052772).
Der letzte Lauf wies auf eine ungültige Accessibility-Rolle der neuen
Informationsbox im Zusammenfassungsdialog hin. `role="note"` wird auf die
von Odoo unterstützte Informationsrolle `role="status"` korrigiert.
Fachlogik, Eingaben, Berechtigungen und Freigaben bleiben identisch.

XML- und Manifest-Syntax sind geprüft. Die tatsächlich importierte Odoo-19-
Methode `IrUiView._validate_classes` akzeptiert das neue Element ohne Warnung;
der Vergleich mit `role="note"` reproduziert die ursprüngliche Warnung.

Der zusätzliche gezielte Community-Upgradeversuch von der eigenen synthetischen
`19.0.5.157.0`-Testdatenbank deckte einen bestehenden Ladefehler auf:
`report_sab_production_document` wurde zuerst mit veralteter Architektur und
erst danach mit der kanonischen Fassung aus `_report_exact.xml` geschrieben.
Bereits installierte Erweiterungen erwarten `//style` und weitere Elemente der
kanonischen Fassung; die sofortige Viewvalidierung brach daher vor den Tests ab
(Exit 255, 0 gestartete Tests, keine erfolgreiche Modulaktualisierung).

Die veraltete doppelte Basisdefinition wird aus der ersten Datei entfernt.
Reportaktion, bestehender XMLID, UTF-8-Kopf und PDF-Reset bleiben erhalten;
die endgültige Basisvorlage und ihre Erweiterungen werden nicht verändert.
Eine neue Odoo-Regression lädt die Dateien im Update-Modus erneut und vergleicht
Basis- und kombinierte Architektur sowie die Identität von View und Reportaktion.
Der notwendige erneute Upgrade-Lauf endete am 09.12.2026 um 10:08 Uhr MEZ mit
**0 failed, 0 error(s) of 34 tests**; alle 34 erwarteten Methoden der drei
gezielten Klassen wurden gestartet. Odoo und der Vollständigkeitsprüfer
lieferten Exitcode 0. Die Datenbank meldet nun `19.0.5.157.1` statt
`19.0.5.157.0`; View- und Reportaktionsidentitäten blieben auch über das
vollständige Modulupdate erhalten. Alle 457 Addondateien waren während des
Laufs unverändert; die eigene PostgreSQL-Instanz wurde sauber beendet.

Beim frühen Laden der Basisansicht erschien einmal noch die Warnung der zuvor
gespeicherten Childansicht. Die neue Childansicht wurde danach geladen; die
abschließende rein lesende Datenbankprüfung bestätigte `role="status"` und
kein `role="note"` im gespeicherten Endstand. Der zusätzliche Warnungsfilter
des lokalen Wrappers meldete deshalb Exitcode 1, während Odoo und alle Tests
erfolgreich waren. Es wird kein vollständig warnungsfreier Upgrade behauptet.
Die bestehende Meldung zur absichtlich fehlenden öffentlichen ACL des privaten
Versandaufnahmemodells bleibt getrennt davon bestehen.

Alle Python-/XML-Dateien des korrigierten Pakets sind syntaktisch geprüft;
die elf isolierten Prüfungen des Integrationslog-Prüfers sind erfolgreich.
Die neue Reportregression ist verbindlich in die GitHub-Auswahl aufgenommen;
zusammen mit den fünf Versandaufnahmeprüfungen umfasst die nächste frische
Community-Installation 225 Zielmethoden.

Der Odoo.sh-Zugang ist inzwischen authentifiziert und direkt lesbar. Auf dem
Entwicklungsbranch wurde Build **43631708** zu `a37c09e8` geprüft. Die Oberfläche
zeigt **„Test: Failed“**, während `install.log` am 09.12.2026 um 10:02:05 Uhr MEZ
**0 failed, 0 error(s) of 512 tests** meldet. Der Fehlerfilter zeigt den bewusst
ausgelösten SQL-Eindeutigkeitskonflikt in
`TestPurchaseDispatchBinding.test_database_unique_mail_identity`:
`sab_purchase_dispatch_binding_unique_mail`. Diese Differenz zwischen Log-
Gesamtergebnis und Buildanzeige ist ausdrücklich keine grüne Odoo.sh-Abnahme.

Der Negativtest prüft künftig genau `UniqueViolation` und den Namen der
betroffenen Datenbankregel. Nur die absichtlich doppelte Anlage und ihr Flush
werden mit Odoos `mute_logger('odoo.sql_db')` umschlossen. Erstanlage,
Savepoint-Behandlung und anschließende Unveränderlichkeitsprüfungen bleiben
ungefiltert. Es wird keine Anwendungsvalidierung oder Datenbankregel entfernt.
Der gezielte echte Community-Lauf auf der eigenen synthetischen Testdatenbank
endete am 09.12.2026 um 10:17 Uhr MEZ mit **0 failed, 0 error(s) of 5 tests**.
Alle fünf Methoden starteten; Odoo und der Teilmengen-Vollständigkeitsprüfer
lieferten Exitcode 0. Es gab keine ERROR-/CRITICAL-Zeile. Die 457 Addondateien
blieben unverändert und die eigene PostgreSQL-Instanz wurde sauber beendet.

Auch der Anwendungszugriff über CONNECT wurde am Build 43631708 geprüft:
Die als temporäre Entwicklungsdatenbank gekennzeichnete Odoo-Startseite und
die SAB-P-Projektübersicht sind erreichbar. Der direkte Odoo.sh-Nachweis für
die Patchversion und die praktische Browserabnahme des Lieferantendialogs
bleiben bis zum neuen Build offen.

## Schrankzeilen, Auswahlführung und Lieferantenzuordnung 19.0.5.157.0 – 09.12.2026

Ausgangscommit `df7099f2f0f160de96355fb81158ced8bb28d499` (`19.0.5.156.0`):
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48257876830)
und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48257876695)
erfolgreich. GitHub meldet für diese SHA keine separaten Odoo.sh-Commitstatus.

Lokal: 330 vorhandene isolierte Python-Tests, 8 Entwurfsaktualisierungs- und
32 Positionsdialogprüfungen, 7 neue Rendererprüfungen sowie 5 isolierte Fälle
der tatsächlichen Positionsaufbereitung bestanden. Python-Syntax von 299
SAB-P-Dateien und JavaScript-Syntax des neuen Renderers geprüft, 139 XML-Dateien
geparst, neue SCSS-Datei mit libsass kompiliert, alle Manifest-Verweise vorhanden.
Diese Prüfungen benötigen keine Odoo-Datenbank. Neue Odoo-Regressionen für
Schrankkopf/zusammengesetzte View, Zusammenfassung und Lieferantenzuordnung
werden im Community-Lauf ausdrücklich ausgewählt.

Eine separate lokale Laufzeit wurde gefunden: Odoo 19.0 Quellcommit
`18c56866f92a529afb278aa2bee118dab8f14f6a`, Python 3.12.16, PostgreSQL 16.2.
Für diesen Lauf wurde ausschließlich ein neuer eigener Cluster mit synthetischen
Testdaten über `127.0.0.1:56157` verwendet; keine vorhandene Datenbank.
Der erste vollständige Lauf erreichte alle 219 Zielmethoden und meldete
`0 failed, 10 error(s) of 219 tests`. Alle zehn Fehler lagen in zwei neuen
Negativtests: Odoos `TransactionCase.assertRaises` akzeptiert keine Tupel von
Ausnahmearten. Vier Assertionstellen wurden auf die konkret erwarteten Klassen
`AccessError` beziehungsweise `ValidationError` berichtigt. Der fachliche Code
blieb dabei unverändert.

Die vollständige Wiederholung auf der weiteren, anfangs leeren Datenbank
`sab_project_regression_157_run2` endete am 09.12.2026 um 09:56 Uhr MEZ mit
**0 failed, 0 error(s) of 219 tests**. Alle 219 erwarteten Zielmethoden wurden
gestartet; Odoo und der repositoryeigene Vollständigkeitsprüfer lieferten
Exitcode 0. Es wurden 84 Module installiert, einschließlich der neuen Views
und ACL. Alle 456 Addondateien waren vor und nach dem Lauf identisch; der
getestete Addon-Gitbaum lautet `7cec474a61941a0f538cf64fec6257d577f883e7`.
Die eigene PostgreSQL-Instanz wurde anschließend sauber beendet.
Dieser Nachweis betrifft eine frische Community-Installation; der Upgrade-
und Browsernachweis auf Odoo.sh bleibt offen. Neue GitHub-Actions-Ergebnisse
werden nach dem gebündelten Branchupdate anhand dessen SHA geprüft.

Separater Nutzernachweis `Eingefügter Text(4).txt`: Odoo.sh-Build **43627718**
meldet am 09.12.2026 um 08:11:15 (Logzeit) **0 failed, 0 error(s) of 495 tests**.
Der SQL-Fehler `sab_purchase_dispatch_binding_unique_mail` entsteht im
Negativtest `TestPurchaseDispatchBinding.test_database_unique_mail_identity`
und wird dort mit `assertRaises(IntegrityError)` erwartet. Der Ausschnitt
enthält keinen eindeutigen Git-SHA/Modulversionswert und beginnt mitten im
Testlauf. Er ist daher kein Nachweis für dieses neue Paket. Eine
Übersetzungswarnung im Merge-Helper sowie die bewusst fehlende öffentliche
ACL des privaten Versandaufnahmemodells bleiben separat zu bewerten.

Aktueller Odoo.sh-Upgrade- und Browsernachweis für das neue Paket bleiben offen.
Einzelheiten und praktische Abnahme: [Schrankzeilen](SCHALTPLAN_SCHRANKZEILEN_2026-12-09.md)
und [Lieferantenzuordnung](LIEFERANTENZUORDNUNG_IM_EINKAUF_2026-12-09.md).

## Entwicklungspaket 19.0.5.151.0 – 09.12.2026

Ausgangscommit `1a27c3dfa17e0b7c6423a79047aa33fca7bd2ff1`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48209938984) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48209938922) erfolgreich; kein Odoo.sh-Commitstatus. 6 neue reine Python-Regressionen und Syntax beider neuer Python-Dateien lokal bestanden; Blob-SHAs identisch. Keine operative Änderung; neue CI und Odoo.sh nicht bestätigt. [Paketnachweis](PURCHASE_DISPATCH_DOCUMENT_19.0.5.151.0.md).

## Entwicklungspaket 19.0.5.150.0 – 09.12.2026

Ausgangscommit `2bd94ca945d287066d371a3671002705dccc0edc`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48201135878) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48201135822) erfolgreich; kein Odoo.sh-Commitstatus. 7 neue isolierte Snapshot-Adaptertests mit ORM-Doubles und Python-Syntaxprüfung der drei geänderten Python-Dateien bestanden. Zwei Odoo-Regressionen ergänzt, lokal nicht ausgeführt. Neue CI, Odoo.sh, echte parallele Transaktionen und Beleg-/Mailbindung offen. [Paketnachweis](PURCHASE_DISPATCH_LOCKED_SNAPSHOT_19.0.5.150.0.md).

## Entwicklungspaket 19.0.5.149.0 – 09.12.2026

Ausgangscommit `4e7e6bc980e6978625bc90cafa163616934b8e32`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48192599969) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48192600018) erfolgreich; kein Odoo.sh-Commitstatus. 6 neue und 6 vorhandene isolierte Gruppenschlüssel-/Digest-Tests lokal bestanden; Syntaxprüfung bestanden. Keine operative Queue-Änderung. Neue CI, Odoo.sh, gesperrte Datenbankintegration und Beleginhaltsbindung offen. [Paketnachweis](PURCHASE_DISPATCH_SIGNAL_DIGEST_19.0.5.149.0.md).

## Entwicklungspaket 19.0.5.148.0 – 09.12.2026

Ausgangscommit `58209eb9fc2070c78cf4881e5ca619d1e484aa9f`: Schnelltests [48182224674](https://github.com/spreyer-prog/sab-p/actions/runs/48182224674) erfolgreich, Community [48182224629](https://github.com/spreyer-prog/sab-p/actions/runs/48182224629) fehlgeschlagen (0 failures, 1 error of 167 tests). Ursache: verzögerte PDF-Anlagenberechnung im Composer-Test beim Flush vor dem Ausnahmeblock. Testphasen getrennt und zwei Report-Regressionen ergänzt; Schutzlogik unverändert. Syntax der drei Methoden lokal geprüft; neues Community-Ergebnis und Odoo.sh nicht bestätigt. [Paketnachweis](PURCHASE_REPORT_REGRESSION_19.0.5.148.0.md).

## Entwicklungspaket 19.0.5.147.0 – 08.12.2026

Ausgangscommit `7cfcb130f3d641bc2e95956a5f31a2c83e0fac0e`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48171934758) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48171934774) erfolgreich; kein Odoo.sh-Commitstatus. Sechs isolierte Report-/Routing-Tests lokal bestanden; neue Python-Quelldateien syntaktisch kompiliert. Neue CI, Odoo-Registry, HTTP-Routing und Upgrade offen. [Paketnachweis](PURCHASE_REPORT_DISPATCH_19.0.5.147.0.md).

## Entwicklungspaket 19.0.5.146.0 – 08.12.2026

Ausgangscommit `8d1fc6924c1628a21c5ea6d8ccc30c3edb1cbe3d`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48161067851) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48161067872) erfolgreich; kein Odoo.sh-Commitstatus. Sechs isolierte Versand-Regressionen lokal bestanden, neue Odoo-Testmethoden syntaktisch kompiliert. Neue CI, Registry, Upgrade und reale Versand-/Druckintegration offen. [Paketnachweis](PURCHASE_DISPATCH_GUARD_19.0.5.146.0.md).

## Entwicklungspaket 19.0.5.131.0 – 08.12.2026

Ausgangscommit `f89c8ffdc46cd72923e9a25dff3d11016d67632c`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48000018495) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48000018483) erfolgreich; kein Odoo.sh-Commitstatus. Vier isolierte Empfängertests lokal bestanden, neue Methoden-/Testausschnitte kompiliert. Neue Odoo-Mailwarteschlangenprüfung, Registry, Upgrade und Zustellprüfung offen. [Paketnachweis](PURCHASE_SIGNAL_NOTIFICATION_19.0.5.131.0.md).

## Entwicklungspaket 19.0.5.130.0 – 08.12.2026

Ausgangscommit `805ab67a9b412ff6bca23bd40938562bc56ba394`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47990983826) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47990983866) erfolgreich; kein Odoo.sh-Commitstatus. Neue Antragsoberfläche, Firmen- und Rollenregeln, vier isolierte Quellcode-/XML-Tests lokal bestanden, drei Odoo-Regressionen ergänzt. [Paketnachweis](PURCHASE_SIGNAL_UI_19.0.5.130.0.md). Neue Registry-/ACL-/UI- und Upgradeprüfung offen; keine verbindliche Bestellsperre.

## Entwicklungspaket 19.0.5.129.0 – 08.12.2026

Ausgangscommit `f84a3638a77172382a9301fc74cc507627a4b719`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47983952829) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47983952764) erfolgreich. Kein Odoo.sh-Commitstatus. Neues privates Antrags- und Entscheidungsmodell, vier isolierte Quellcode-Vertragstests bestanden, drei Odoo-Tests vorbereitet, keine verbindliche Bestellsperre. [Paketnachweis](PURCHASE_SIGNAL_REQUEST_19.0.5.129.0.md). Neue Datenbanktests und Upgrade bleiben offen.

## Entwicklungspaket 19.0.5.128.0 – 08.12.2026

Ausgangscommit `9c74e43ab9cf30d7cae2844bc9c203d41fb3e617`: [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47976077057) und [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47976076851) erfolgreich; kein Odoo.sh-Commitstatus. Neue Modell- und isolierte Testdatei lokal kompiliert, vier isolierte SQL-Vertragstests bestanden, Blob-SHAs abgeglichen. Zwei weitere Odoo-Tests vorbereitet, Methodenausschnitt lokal kompiliert. Neue CI, konkurrierende Transaktionen und Odoo.sh-Upgrade offen; siehe [Paketnachweis](PURCHASE_SIGNAL_LOCKING_19.0.5.128.0.md).

## Entwicklungspaket 19.0.5.127.0 – 08.12.2026

Ausgangscommit `a8712efaf852fbe8af5afc26e8741ce33dfc0982`: [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47967549411) und [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47967549383) erfolgreich; kein Odoo.sh-Commitstatus. Fünf neue isolierte Tests bestanden, fünf Python-Quelldateien kompiliert und Git-Blob-SHAs abgeglichen. Zwei weitere Odoo-Transaktionstests in der bestehenden Community-Auswahl. Ergebnis des neuen Commits und Odoo.sh-Upgrade offen; siehe [Paketnachweis](PURCHASE_SIGNAL_KEY_V2_19.0.5.127.0.md).

## Entwicklungspaket 19.0.5.126.0 – 08.12.2026

Ausgangscommit `d2c820563866684d991708b6af4e604b8d12ce8d`: [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47959713000) und [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47959712955) erfolgreich; kein Odoo.sh-Commitstatus. Drei neue Python-Dateien lokal kompiliert, vier isolierte Tests bestanden, Git-Blob-SHAs abgeglichen. Drei neue Odoo-Transaktionstests registriert; Ergebnis für neuen Commit offen. Siehe [Paketnachweis](PURCHASE_SIGNAL_UOM_REVISION_19.0.5.126.0.md).

## Entwicklungspaket 19.0.5.125.0 – 08.12.2026

Ausgangscommit `8e60359fbb855ec55b4f3a13d3bcf06e2227b0c0`: [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47950107662) und [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47950107674) erfolgreich; kein Odoo.sh-Commitstatus. Neue Bestellrevisionslogik und zwei Testdateien lokal kompiliert, vier isolierte Tests bestanden, Git-Blob-SHAs abgeglichen. Drei neue Odoo-Tests im Community-Workflow vorgesehen; Ergebnis für neuen Commit offen. Siehe [Paketnachweis](PURCHASE_SIGNAL_ORDER_REVISION_19.0.5.125.0.md).

## Entwicklungspaket 19.0.5.124.0 – 08.12.2026

Die Ausgangsbasis `e63b06a9bb308910639db4027e01e3eef96a59b1` ist in beiden GitHub-Workflows erfolgreich ([Schnelltests 47940907655](https://github.com/spreyer-prog/sab-p/actions/runs/47940907655), [Community 47940907727](https://github.com/spreyer-prog/sab-p/actions/runs/47940907727)). Kein Odoo.sh-Commitstatus. Das neue Paket ergänzt die serverseitige, noch nicht als Bestellsperre eingesetzte Ermittlung des aktuellen Artikelfreigabe-Geltungsbereichs einschließlich Einheitenumrechnung. Vier isolierte Rechentests bestanden, drei neue Python-Dateien syntaktisch geprüft und Git-Blob-SHAs abgeglichen. Drei weitere Odoo-Regressionen in der verbindlichen Community-Auswahl; Ergebnis offen. [Paketnachweis](PURCHASE_SIGNAL_SCOPE_19.0.5.124.0.md).

## Entwicklungspaket 19.0.5.123.0 – 08.12.2026

Die Ausgangsbasis `6e070d66be9fe5f4868c767465fd1a44182d4a04` ist in beiden GitHub-Workflows erfolgreich (Schnelltests 47929346252, Community 47929346338). Kein Odoo.sh-Commitstatus. Das neue Paket ergänzt die explizite Positionsrevision und drei verpflichtende Community-Regressionen; vier isolierte Tests lokal grün und neue Python-Dateien syntaktisch geprüft. Aktuelle Datenbank-/Upgrade-Abnahme noch offen. [Paketnachweis](PURCHASE_SIGNAL_LINE_REVISION_19.0.5.123.0.md).

## Ampel-Regelrevision und Community-Testlücke – 07.12.2026

Ausgangscommit `b6d79902830422e44db70bd1bea723c891e2d8e7`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47925339469) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47925339354) erfolgreich. Der Community-Workflow wählte `TestSabStandardPurchaseBridge` jedoch nicht aus; der vorherige Regressionstest zur Altpaketfreigabe ist dadurch nicht nachgewiesen. Die Testauswahl wird um diese Klasse und die vier neuen ORM-Regressionsmethoden ergänzt. Drei isolierte Revisions-Tests und die Syntax aller drei neuen Python-Dateien wurden lokal erfolgreich geprüft; deren Git-Blob-SHAs stimmen mit den geprüften Dateien überein. Version `19.0.5.122.0`: [Paketbeschreibung und Abnahmegrenzen](PURCHASE_SIGNAL_RULE_REVISION_19.0.5.122.0.md). Kein Odoo.sh-Status der Ausgangsbasis verfügbar. Neue Datenbank-/Upgrade-Abnahme offen.

## Regression der Altpaket-Freigabe – 07.12.2026

Der vom Nutzer gezeigte Odoo.sh-Testfehler in `test_standard_purchase_bridge.py:281` (1 Failure, 0 Errors, 429 Tests laut Screenshot; genaue SHA-Zuordnung offen) tritt bereits bei der SQL-Testdatenerzeugung auf, vor der Bestellerzeugung. Auf Basis `a4498c400a99d1080224cbfdd0f4a4a8e71f4966` wird der ORM-Flush der drei Freigabefelder vor der SQL-Manipulation ergänzt. Alle bisherigen Assertions bleiben unverändert. Hypothese: ausstehende ORM-Schreibvorgänge überschreiben den künstlichen Altstatus beim Cache-Invalidieren. Kein Anwendungs- oder Migrationscode geändert; Bestätigung durch echten Odoo.sh-Test bleibt erforderlich. GitHub Community und Schnelltests der Ausgangsbasis waren erfolgreich, nicht automatisch die des neuen Commits.

## Community-Integration – erster echter Datenbanklauf, 07.12.2026

Ausgangscommit `901dfb2225848b9024434cadefbcdd7b8c4b3c6c`, Version `19.0.5.121.0`: [Actions 47874491278](https://github.com/spreyer-prog/sab-p/actions/runs/47874491278) meldet **2 fehlgeschlagene, 0 fehlerhafte von 101 Tests**. Beide Abbrüche betreffen die falsche Annahme eines fehlenden Verkaufsauftrags-Lesezugriffs trotz impliziter Odoo-Lagerrechte. Zwei Testvarianten je Einkaufsablauf (native Standardrolle sowie tatsächlich gesperrter Verkaufszugriff in der Testdatenbank) sind vorbereitet; keine installierten Rechte geändert. Details und neue Abnahmegrenzen: [Einkäufer-Rollentests](ODOO19_PURCHASER_ROLE_REGRESSION_2026-12-07.md). Kein aktueller Odoo.sh-Nachweis.

## Zusätzliche Community-Integration – 07.12.2026

Siehe [separater Odoo-19-Community-Workflow](ODOO19_COMMUNITY_INTEGRATION_CI_2026-12-07.md). Dieser ergänzt die isolierten Schnelltests um einen unabhängigen, frischen Community-Datenbanklauf mit synthetischen Testdaten. Die vollständige Odoo.sh-/Enterprise-/Upgrade-Abnahme bleibt separat erforderlich. Das Ergebnis des ersten Community-Laufs muss am tatsächlichen Workflow-Commit ausgewertet werden.

## Entwicklungsstand: 07.12.2026, Version 19.0.5.121.0

Ausgangscommit `fe43a294b604225cb83f7785ac4815598e63d26f`: [GitHub Actions 47838017292](https://github.com/spreyer-prog/sab-p/actions/runs/47838017292) erfolgreich; kein Odoo.sh-Commitstatus. Das neue Paket härtet den reinen Bestellfreigabeschreibschutz. 11 isolierte Testmethoden bestanden, drei Odoo-Regressionen vorbereitet, nicht ausgeführt. [Paketnachweis](PURCHASE_APPROVER_SCOPE_19.0.5.121.0.md). Der aktuelle Integrationsnachweis ist offen; keine Abnahme aus älteren Logs ableiten.

## Entwicklungsstand: 07.12.2026, Version 19.0.5.120.0

Ausgangscommit `30b7000bba9287e4a714cdb8221d348e1ce9010c`: GitHub Actions [47812300670](https://github.com/spreyer-prog/sab-p/actions/runs/47812300670) erfolgreich; kein Odoo.sh-Commitstatus gemeldet. Die neue Anzeigeerweiterung und ihr isolierter Quellcode-/XML-Test sind in [MATERIAL_SIGNAL_VISIBILITY_19.0.5.120.0.md](MATERIAL_SIGNAL_VISIBILITY_19.0.5.120.0.md) beschrieben. Odoo.sh-Integration für den neuen Commit bleibt offen. Kein Eingriff in Bestell- oder Lagerhistorie.

## Vorheriger Entwicklungsstand: 07.12.2026, Version 19.0.5.119.0

Das Korrekturpaket baut auf `151624f50476325b516559f09c45c0c6e7352758` (Version `19.0.5.118.0`) auf und wird ausschließlich auf `agent/leitfaden-gesamtstand` veröffentlicht. Die Bestellwege der neuen Materialübersicht und die Odoo-19-Testkompatibilität werden konkret korrigiert. Details: [MATERIAL_WORKFLOW_FIX_19.0.5.119.0.md](MATERIAL_WORKFLOW_FIX_19.0.5.119.0.md).

### Tatsächlich übergebener Odoo.sh-Befund

- Quelle: vom Nutzer hochgeladenes Protokoll `Eingefügter Text(2).txt`, Build-/Datenbankkennung `spreyer-prog-sab-p-agent-leitfaden-gesamtstand-43465180`.
- Abschluss am **07.12.2026, 12:20 Uhr Europe/Berlin**: **3 fehlgeschlagene Tests, 6 Fehler bei 150 gemeldeten Tests**, Prozessende mit Fehlercode 1.
- Die sechs sichtbaren Fehler entstehen durch Tuple-Argumente in Odoos `TransactionCase.assertRaises`. Die Ausführung wird nach Erreichen der Fehlergrenze abgebrochen; spätere Tests sind nicht als bestanden anzusehen.
- Der sichtbare fehlgeschlagene Test 50 erwartet eine native Odoo-Bestellung, erhält über den alten Bestelleinstieg jedoch keine native Bestellverknüpfung. Derselbe falsche Bestellweg ist in der neuen Artikelübersicht vorhanden und wird im Anwendungscode korrigiert.
- Der Ausschnitt beginnt erst um 12:11 Uhr Europe/Berlin, kurz vor Test 40. Zwei frühere Assertion-Fehler fehlen. Die Tests 28 und 38 enthalten denselben nachgewiesenen falschen Einstieg; ihre Zuordnung zu den zwei fehlenden Logmeldungen bleibt eine aus dem Code abgeleitete Erklärung.
- Ein Git-SHA ist im Ausschnitt nicht enthalten. Die enthaltenen Testnamen und Quellzeilen gehören zum neuen Materialworkflow-Paket; eine SHA-genaue Buildzuordnung ist damit noch nicht belegt.
- Der ältere hochgeladene Text `Eingefügter Text(1).txt` betrifft Build `43451991` mit 0 Fehlern bei 368 Tests. Er enthält die fehlenden Meldungen dieses neueren Builds nicht.

### Abnahmegrenze des Korrekturpakets

Die lokalen Prüfungen und der Odoo-Modulimport werden im Paketnachweis dokumentiert. Sie ersetzen keinen erneuten Odoo.sh-Lauf des Korrekturcommits. Hier kann weiterhin kein PostgreSQL-Socket angelegt werden; es wurde keine externe oder produktive Datenbank verwendet. Ein erfolgreicher aktueller Odoo.sh-Abschluss ist offen. Die ursprüngliche Fehlermeldung darf weder durch einen grünen Schnelltest noch durch die spätere Demo-Ladephase überdeckt werden.

## Vorheriges Entwicklungspaket: 07.12.2026, Version 19.0.5.118.0

Das zusammenhängende Materialworkflow-Paket baut auf `e8b894900b1146e9476405471fe1ccba06787f4b` (Version `19.0.5.117.0`) auf und wird ausschließlich auf `agent/leitfaden-gesamtstand` veröffentlicht. Inhalt und reproduzierbare Prüfungen stehen in [MATERIAL_WORKFLOW_19.0.5.118.0.md](MATERIAL_WORKFLOW_19.0.5.118.0.md).

- Lokale isolierte Python-Berechnungen/-Regressionen sowie die beiden vorhandenen JavaScript-Prüfungen laufen erfolgreich. Die genaue Abschlussprüfung ist im Paketnachweis beschrieben.
- Der aktuelle SAB-P-Code lässt sich mit dem offiziellen Odoo-19.0-Modullader importieren. Das ist keine Registry-/Datenbankprüfung.
- Ein eigener lokaler PostgreSQL-Teststart wurde versucht. Der Server konnte sein privates Unix-Socket nicht anlegen (`Operation not permitted`); damit konnten hier keine echten Odoo-Transaktionstests oder Upgrades gestartet werden. Keine externe oder produktive Datenbank wurde verwendet.
- Der vorherige GitHub-Schnelltestlauf für `e8b8949` war erfolgreich: [Actions 47798686684](https://github.com/spreyer-prog/sab-p/actions/runs/47798686684). Dieses Ergebnis gilt nicht automatisch für den neuen Paketcommit.
- GitHub Actions für den tatsächlich veröffentlichten Commit `151624f50476325b516559f09c45c0c6e7352758`: [Actions 47805314143](https://github.com/spreyer-prog/sab-p/actions/runs/47805314143), beide isolierten Prüfjobs erfolgreich. Der anschließend übergebene reale Odoo.sh-Fehlerbefund ist oben dokumentiert; er wird durch diese Schnelltests nicht widerlegt. `main` bleibt unberührt.

Die nachfolgenden Abschnitte dokumentieren frühere Prüfungen und sind keine Aussage über den aktuellen Head.

## Historische technische Prüfung: 23.11.2026

Dies ist eine Statusdokumentation, keine Odoo.sh-Freigabe.

## Branch und Codebasis

- Repository: `spreyer-prog/sab-p`
- Entwicklungsbranch: `agent/leitfaden-gesamtstand`
- Letzter Commit mit Änderungen an Odoo-Moduldateien: `44eb6eb20a2760df701d106b622718590980926e` (29.10.2026).
- Letzter Commit mit Änderungen an den isolierten CI-Prüfungen: `1a2e21ebcd29ed7e8a30f9aa601f1867d5c6d312` (17.11.2026); die folgenden Commits betreffen Dokumentation. Keine Odoo.sh-Abnahme für diese Stände.
- Modulversion laut `addons/sab_project/__manifest__.py`: **`19.0.5.113.0`**
- `main`: `28056e70766fdbb9072b23b2a9679dcdb307a902`; bei dieser Prüfung unverändert.

## Verifizierte Ergebnisse (nicht verwechseln)

| Prüfsystem | Stand | Ergebnis / Nachweis |
| --- | --- | --- |
| GitHub Actions: isolierte Python-/JavaScript-Regressionen | Code-/CI-Commit `1a2e21e` | **Erfolgreich** am 17.11.2026: 54 isolierte Python-Tests, 8 Node-Tests und 32 weitere isolierte Frontend-Prüfungen. [Workflow-Lauf](https://github.com/spreyer-prog/sab-p/actions/runs/44088463318) |
| GitHub Commit Statuses: `ci/odoo.sh (dev)` | `1a2e21e`, vorheriger Code-Commit `44eb6eb` | **Keine Statusmeldungen vorhanden**. Dies beweist weder einen grünen noch einen fehlgeschlagenen Odoo.sh-Build. |
| Odoo.sh-Lauf / Datenbankupgrade / Odoo-Integrationstests | aktuelle Modulversion `19.0.5.113.0` | **Nicht verifiziert**: kein direkter Zugriff auf Odoo.sh-Buildlogs und kein erfolgreicher Odoo.sh-Status des aktuellen Entwicklungscommits verfügbar. |
| Odoo.sh `ci/odoo.sh (production)` auf `main` | `28056e7` (08.08.2026) | GitHub liefert **`success`** für diesen historischen Produktionscommit. Das ist **keine** Abnahme des Entwicklungsbranches. |
| Älterer Odoo.sh-Entwicklungsstand | `19.0.5.35.0` (historische Abnahme) und Basisstand vom 20.08.2026 | Die älteren grünen Prüfergebnisse sind in `docs/BRANCH_ABNAHME.md` und `docs/LEITFADEN_GESAMTSTAND.md` dokumentiert; sie bestätigen **nicht** die aktuelle Version. |

### Neuer Befund vom 23.11.2026: Übergang der Odoo.sh-GitHub-Rückmeldung

GitHub-Commitstatus wurde an mehreren tatsächlichen Commits des **gleichen Entwicklungsbranches** verifiziert. Die zeitliche Eingrenzung ist zuverlässiger als die bisher nur grobe Aussage „seit Mitte August keine Statusmeldungen“:

| Commit (GitHub) | Commit-Zeit (UTC) | Dateiänderung | Gemeldeter `ci/odoo.sh (dev)`-Status |
| --- | --- | --- | --- |
| [`8bac24ac54e2`](https://github.com/spreyer-prog/sab-p/commit/8bac24ac54e2c8ff34b3a1523c881abc509c7414) | 17.08.2026, 07:24 | `addons/sab_project/security/ir.model.access.csv` | **success** |
| [`f136d3eeb119`](https://github.com/spreyer-prog/sab-p/commit/f136d3eeb119b3e6c991b270e8d544d75615a060) | 17.08.2026, 13:29 | nur `ROADMAP.md` | **pending**; GitHub zeigt keinen abschließenden Erfolg |
| [`55ed1ebeadec`](https://github.com/spreyer-prog/sab-p/commit/55ed1ebeadec04acc31d45dffcd052e2f5e95825) | 17.08.2026, 13:32 | nur `ROADMAP.md` | **kein Status vorhanden** |
| [`44eb6eb20a27`](https://github.com/spreyer-prog/sab-p/commit/44eb6eb20a2760df701d106b622718590980926e) | 29.10.2026 | letzter Modulcode-Commit | **kein Status vorhanden** |
| [`33d86851ba91`](https://github.com/spreyer-prog/sab-p/commit/33d86851ba915852a3b40e54c15ba1bd366401db) | 21.11.2026 | Dokumentation | **kein Status vorhanden** |

**Folgerung:** Odoo.sh hat am 17.08.2026 nachweislich noch einen grünen GitHub-Entwicklungsstatus übermittelt. Der unmittelbar später geprüfte Commit blieb auf `pending`, der nächste zeigt gar keinen Status. Das beweist **keine** bestimmte Fehlerursache und insbesondere weder einen gescheiterten Build noch einen defekten Token. Zunächst ist direkt in Odoo.sh zu prüfen, ob der Entwicklungsbranch noch als Build-Branch geführt wird, welcher Git-SHA dort zuletzt gebaut wurde und ob für `f136d3e` ein laufender/abgebrochener Build existierte. **Erst danach** ggf. GitHub-Statusrechte und Webhook prüfen. Ein `ROADMAP.md`-Commit ist kein Odoo-Integrationstest.

Der Stand der letzten gezielten Prüfung vor dieser Dokumentationsänderung war Branch-Head `33d86851ba915852a3b40e54c15ba1bd366401db`; aktueller Modulcode und Modulversion blieben unverändert. Ein Odoo.sh-Buildlog war weiterhin nicht abrufbar.

### Grenzen der Schnelltests

Die isolierten Tests prüfen Syntax, Materiallogik und Frontend-Verträge mit Mocks. Sie starten **weder Odoo 19 noch PostgreSQL**, führen **kein Modulupgrade** und **keine** echten Odoo-`TransactionCase`-Tests aus. Ein grüner GitHub-Actions-Workflow darf niemals als grüner Odoo.sh-Build ausgegeben werden.

## Konkreter Blocker und Prüfweg

1. In [Odoo.sh Builds](https://www.odoo.sh/project/spreyer-prog-sab-p/builds) den Branch `agent/leitfaden-gesamtstand` und dessen zuletzt tatsächlich gebauten Git-SHA ermitteln.
2. Den neuesten Build auf **success/error/failure**, Upgrade-Ergebnis, Odoo-19-Tests und Log-Warnings prüfen. Bei Fehlern den ersten ursächlichen Traceback und betroffene Modul-/Datenbankoperation notieren.
3. Falls der Odoo.sh-Build grün ist, aber GitHub unter `ci/odoo.sh (dev)` keinen Commitstatus erhält: Odoo.sh-Branch-/Statusintegration, App-/Token-Rechte (`Commit statuses: Read and write`), GitHub-Zugriff und Webhook prüfen. Der konkrete Grund ist bislang **nicht nachgewiesen**.
4. Erst wenn der aktuelle Entwicklungs-**Code**-Commit durch einen echten Odoo.sh-Lauf grün bestätigt ist, weitere riskante Odoo-Modell-/View-/Migrationsänderungen vornehmen und nach jedem Schritt den neuen Build wieder bestätigen.
5. Keine ungeprüfte Produktivänderung, kein automatischer Merge nach `main`. Die praktische Produktivabnahme erfolgt separat anhand `docs/PRODUKTIVSETZUNG_CHECKLISTE.md`.

## Historie

Am 16.08.2026 war die Rückmeldung von Odoo.sh-Commitstatus an GitHub als aktiviert dokumentiert. Zu diesem Zeitpunkt waren eine auf `sab-p` begrenzte Berechtigung `Commit statuses: Read and write` und der Entwicklungsbranch `agent/leitfaden-gesamtstand` vermerkt. Diese historische Dokumentation ersetzt keine aktuelle Berechtigungs- oder Funktionsprüfung; keine Tokens oder Zugangsdaten sind hier abgelegt.

## Codeprüfung 21.11.2026 – noch nicht laufzeitbestätigtes Dispositionsrisiko

**Prüfbefund (Quellcodeanalyse, kein Odoo-Integrationstest):** Bei mehreren offenen Materialanforderungen für **dasselbe Produkt** kann die **ausdrücklich angewählte** Mindestbestandsauffüllung möglicherweise mehrfach in Bestellvorschlägen berücksichtigt werden. In `addons/sab_project/models/sab_minimum_stock_fix.py` berechnet `_compute_minimum_stock_replenishment` den Produkt-Mindestbestandsfehlbetrag pro Anforderung aus dem gemeinsamen Produktbestand und den offenen Bedarfen. `addons/sab_project/models/sab_minimum_stock.py`, Methode `_sab_policy_order_quantity`, addiert diesen Wert bei aktivierter `include_minimum_stock_replenishment`-Option **für jede Anforderung einzeln**. Die vorhandenen `test_minimum_stock_and_delivery_overdue.py`-Tests legen jeweils nur **eine** Materialanforderung an; ein Test mit zwei Anforderungen desselben Produkts fehlt.

**Rechenbeispiel zur Reproduktion (hypothetisch, nicht als Datenbank-Istwert behauptet):** Produkt A: zwei offene Anforderungen mit jeweils 6 Stück Fehlbestand, frei verfügbar 0, unbestellt, Mindestbestand 5. Gesamter Projektfehlbestand 12 Stück; einmalige optionale Mindestbestandsauffüllung 5 Stück, also insgesamt 17 Stück. Wenn beide Anforderungen jeweils den gesamten Auffüllwert 5 addieren, ergeben sich zwei Vorschläge à 11 Stück = 22 Stück, also 5 Stück zu viel.

**Verbindlicher Prüf- und Abnahmeschritt nach Wiederherstellung eines echten Odoo.sh-Buildnachweises:**
1. In einem `TransactionCase` zwei offene Anforderungen für dasselbe Produkt, unterschiedliche Schränke/Projekte und eine gemeinsame Mindestbestandsregel erzeugen.
2. Ohne aktivierte Auffüllung exakt den realen Fehlbestand pro Position prüfen (keine automatische Rundung).
3. Auffüllung einmal und bei beiden Positionen aktivieren; die **gesamte** optional aufgefüllte Bestellmenge darf den gemeinsam berechneten Mindestbestandsfehlbetrag nur **einmal** zusätzlich zum Projektfehlbestand enthalten.
4. Bereits bestellte, teilweise empfangene und zurückgesendete Mengen sowie unterschiedliche Lieferanten als weitere Fälle prüfen; Projekt-/Schrankzuordnung und historische Preise müssen erhalten bleiben.
5. Erst nach bestandenem Odoo-19-Integrationstest und neuem grünen Odoo.sh-Build eine technische Korrektur als verifiziert bezeichnen.

**Status:** Verdachtsfall dokumentiert; **kein** Odoo-Modellcode, keine Bestellungen und keine Produktivdaten geändert. Die isolierten GitHub-Actions-Tests decken diese Mehrfachkonstellation derzeit nicht ab.

## 09.12.2026 – Versand-Belegadapter 19.0.5.152.0

Ausgangscommit `2af05b85fa34825ea8a583515398b8732a2ce76b`: [isolierte CI](https://github.com/spreyer-prog/sab-p/actions/runs/48217733087) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48217733100) erfolgreich. Kein Odoo.sh-Commitstatus. Neuer Adapter: 7 isolierte Tests und Syntax der beiden Modellmodule und des Testmoduls bestanden; zwei zusätzliche Odoo-Testmethoden syntaktisch geprüft, noch nicht in Odoo ausgeführt. Neue CI und Odoo.sh separat nachweisen; keine Produktivdaten oder operative Versandänderung.

## 09.12.2026 – Versand-Umschlag 19.0.5.153.0

Ausgangscommit `a3575991475405ec4daa3589c1d84590dc6ef11d`: [isolierte CI](https://github.com/spreyer-prog/sab-p/actions/runs/48225781320) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48225781283) erfolgreich. Kein Odoo.sh-Commitstatus. 7 neue isolierte Python-Tests und Syntax der beiden neuen Python-Dateien lokal erfolgreich. Keine operative Versandänderung. Neue CI und Odoo.sh gesondert nachweisen. [Paketnachweis](PURCHASE_DISPATCH_ENVELOPE_19.0.5.153.0.md).

## 09.12.2026 – Native Mailvarianten 19.0.5.154.0

Ausgangscommit `aa41ee19dff328641ecedfaba45ac2151f8eb4ec`: [isolierte CI](https://github.com/spreyer-prog/sab-p/actions/runs/48232389159) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48232389191) erfolgreich. Kein Odoo.sh-Commitstatus. 9 isolierte Tests (6 Datenvertrag, 3 private Adaptermethode mit Mocks) und Syntax der drei Python-Dateien lokal erfolgreich; getestete Blobs geprüft. Keine operative Mailänderung. Neue CI und Odoo.sh separat nachweisen. [Paketnachweis](PURCHASE_DISPATCH_PREPARED_19.0.5.154.0.md).

## 09.12.2026 – Versandaufnahme-Persistenz 19.0.5.155.0

Ausgangscommit `cc3269aeb034f275c538e035924b500d86c84615`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48241513317) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48241513300) erfolgreich. Kein Odoo.sh-Commitstatus. 8 isolierte Python-Tests mit simulierten ORM-Aufrufen und Syntaxprüfung der beiden neuen Python-Dateien bestanden; Blob-SHAs identisch. Neue private Tabelle ohne operative Aufrufe; Odoo-Registry, Upgrade und neue CI noch nicht bestätigt. [Paketnachweis](PURCHASE_DISPATCH_BINDING_19.0.5.155.0.md).

## 09.12.2026 – Versandaufnahme ORM-/ACL 19.0.5.156.0

Ausgangscommit `9d184ff3d3ce14d23069442036a6bce697550584`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48249580246) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48249580222) erfolgreich; 0 failed, 0 error(s) of 173 tests. Erwartete Warnung wegen bewusst fehlender öffentlicher ACL für den privaten Store bestätigt. Kein Odoo.sh-Commitstatus. Fünf neue Odoo-Regressionen syntaktisch geprüft, noch nicht in Odoo ausgeführt; keine operative Versandänderung. [Paketnachweis](PURCHASE_DISPATCH_BINDING_ORM_19.0.5.156.0.md).

## Entwicklungspaket 19.0.5.160.0 – 09.12.2026

Ausgangscommit `d95cc640c2dd6be081709e63bb85bde8dd07817a`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48288000509) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48288000478) erfolgreich; kein Odoo.sh-Commitstatus. 11 isolierte RFQ-Adaptertests mit ORM-Doubles und Python-Syntax der neuen Dateien bestanden. Neue echte Odoo-Regression ergänzt; Community-CI und Odoo.sh für den neuen Commit noch offen. Keine operative Bestelländerung. [Paketnachweis](MINIMUM_STOCK_NATIVE_RFQS_19.0.5.160.0.md).

## Entwicklungspaket 19.0.5.162.0 – 09.12.2026

Neun isolierte Regressionstests für die explizite Lagervorprüfung und Python-Syntax bestanden. Neuer Odoo-Test syntaktisch als Methodenauszug geprüft; Integration noch offen. Nach Veröffentlichung der unabhängigen Lieferanten-UI auf `5b08c87ef3001c92375ad78a4f2129845c28be9b` wurden die geprüften neuen Dateien ohne Änderung auf diesen Stand übernommen; bestehende Planerbasis und Testdatei sind unverändert, alle parallelen UI-Änderungen bleiben erhalten. Schnelltests der Zwischenversion 161.0 erfolgreich, Community-Integration beim Abgleich noch laufend. Kein direkter Odoo.sh-Nachweis für die neue SHA; siehe dokumentierten 514-Test-Nachweis zur früheren SHA `5647cbeb` oben. Keine operative Bestell-/Reservierungsänderung. [Paketnachweis](MINIMUM_STOCK_REQUIREMENT_SCOPE_19.0.5.162.0.md).

## Entwicklungspaket 19.0.5.163.0 – 09.12.2026

Ausgangscommit `a03b1bdcd81cc3611e038adc074224201b98c2be`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48309818980) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48309819023) erfolgreich. Kein Odoo.sh-Commitstatus. Zehn isolierte Reservierungsdiagnosetests und Syntax der zwei neuen Python-Dateien bestanden. Keine operative Bestell-/Reservierungsänderung. Neue CI und Odoo.sh separat nachweisen. [Paketnachweis](MINIMUM_STOCK_RESERVATION_AUDIT_19.0.5.163.0.md).

## Entwicklungspaket 19.0.5.165.0 – 09.12.2026

Ausgangscommit `b6a12f5afaf3462b665303cf89eadf7d04492ded`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48331103283) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48331103352) erfolgreich. Kein Odoo.sh-Commitstatus. Neun isolierte Quant-Tests und Python-Syntax bestanden. Keine operative Änderung; neuer CI-/Odoo.sh-Nachweis offen. [Paketnachweis](MINIMUM_STOCK_NATIVE_QUANTS_19.0.5.165.0.md).

## Entwicklungspaket 19.0.5.167.1 – 09.12.2026

Ausgangscommit `d3a79bd0846a10329c7b1e59b77ed1a132dfc980`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48369351484) erfolgreich; [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48369351651) fehlgeschlagen (0 failed, 1 error(s) of 228 tests, 18:06:49 UTC). Ursache im neuen Reservierungszyklus: ungültiges Legacy-Feld `name` beim Anlegen von `stock.move`. Keine Odoo.sh-Statusmeldung. Korrektur ausschließlich Testfixture, keine Änderung der Sollwerte. Neun isolierte Reservierungsabgleichstests erneut erfolgreich, Syntax des korrigierten Methodenauszugs geprüft. Neuer Community-/Odoo.sh-Nachweis offen. [Paketnachweis](MINIMUM_STOCK_RESERVATION_CYCLE_FIX_19.0.5.167.1.md).

## Entwicklungspaket 19.0.5.168.0 – 09.12.2026

Ausgangscommit `9631127c66936532e0d11a2f36e47d27d442fd21`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48380677619) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48380677591) erfolgreich. Kein Odoo.sh-Commitstatus. Drei isolierte Datenvertragstests und Python-Syntax der neuen Dateien sowie des neuen Odoo-Methodenauszugs lokal erfolgreich. Neue CI und Odoo.sh getrennt nachweisen. Keine operative Lagerzuordnung. [Paketnachweis](MINIMUM_STOCK_SCOPE_BINDING_19.0.5.168.0.md).

## Entwicklungspaket 19.0.5.171.0 – 10.12.2026

Ausgangscommit `1017020c1abee2d5c682fa1b806494a289024540`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48416725384) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48416725374) erfolgreich; kein Odoo.sh-Commitstatus. Vier neue Python-Dateien syntaktisch und fünf isolierte Sperrvertragstests lokal geprüft. Neuer Odoo-Test registriert, nicht lokal ausgeführt. Keine operative Bestell-/Reservierungsänderung. [Paketnachweis](MINIMUM_STOCK_TRANSACTION_GATE_19.0.5.171.0.md).

## PostgreSQL-Parallelprüfung (CI-Paket, 10.12.2026)

Ausgangscommit `323b32b67c364cdbc55027c61c5dcf6d419d46aa`, Modulversion 19.0.5.171.0: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48426679522) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48426679666) erfolgreich; kein Odoo.sh-Commitstatus. Fünf bestehende isolierte Tests lokal erneut erfolgreich, neuer Prüfer syntaktisch und hinsichtlich CI-Schutz geprüft, Workflow-YAML/Bash geprüft. Fünf neue PostgreSQL-Tests noch nicht ausgeführt; keine operative Änderung. [Nachweis](MINIMUM_STOCK_TRANSACTION_GATE_POSTGRES_CI_2026-12-10.md).

## Entwicklungspaket 19.0.5.172.0 – 10.12.2026

Ausgangscommit `0c83639b3827bd5c793591fc522133dc6c27c01e`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48436109554) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48436109491) erfolgreich. Joblog: 0 failed, 0 error(s) of 230 tests; zusätzliche echte PostgreSQL-Parallelprüfung 5/5 erfolgreich. Kein Odoo.sh-Commitstatus. Neue rein lesende Fehlmengendiagnose: acht isolierte Tests mit Adapter-Doubles und Python-Syntax erfolgreich, Blob-Identität beider Python-Dateien bestätigt. Neue CI und Odoo.sh separat prüfen. Keine operative Änderung. [Paketnachweis](MINIMUM_STOCK_PHYSICAL_DEFICIT_19.0.5.172.0.md).

## 10.12.2026 – Native Bedarfsidentität 19.0.5.177.3

Ausgangs-SHA c2d5a9024412762f6f4e0643ba0f6f147707fbab: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48499756440), [Community](https://github.com/spreyer-prog/sab-p/actions/runs/48499756463) erfolgreich. Gelesene Logs: 508 Python, 258 reguläre Odoo-Tests, fünf PostgreSQL-Paralleltests; beide separaten Mindestbestands-Solltests weiterhin 20 statt 15. Kein GitHub-Odoo.sh-Status. Elf isolierte Guard-Tests lokal erfolgreich, fünf neue Erwartungen gegen lokal rekonstruierte Ausgangsfassung fehlgeschlagen; drei Python-Dateien syntaktisch geprüft und Git-Blobs abgeglichen. Zwei neue native Zieltests; aktueller Community-/Odoo.sh-Nachweis offen. [Paketnachweis](NATIVE_PURCHASE_REQUIREMENT_IDENTITY_19.0.5.177.3.md).

## 11.12.2026 – Liefermengenerfassung 19.0.5.178.16

Ausgangs-SHA `2bb9c9d343a683be0dabb1d41b6f115f3db02f43`. Schnelltests [48702618072](https://github.com/spreyer-prog/sab-p/actions/runs/48702618072) success; Community [48702618112](https://github.com/spreyer-prog/sab-p/actions/runs/48702618112) failure. Tatsächlich gelesenes Joblog 149705709599: 0 failed, 1 error(s) of 282 tests. TestSabStandardReceiptSecurity.test_receipt_entry_mixed_partial_rest_and_duplicate bricht bei der synthetischen Bestellanlage ab, bevor der Dialog gebucht wird: die beiden per product.product.copy erzeugten Varianten liefern im INSERT keinen Artikelnamen, keine Produkt-ID und keine Einheit; NOT NULL auf purchase_order_line.name. Derselbe Testaufbau mit Kopien war schon früher problematisch. Jetzt wie im bestehenden erfolgreichen Dreiartikel-Wareneingangstest zwei eigenständige benannte Lagerartikel explizit erzeugen, Name, Einheit und drei unterschiedliche IDs vor Bestellanlage prüfen. Mengen, Preise, Rollen und sämtliche nachfolgenden Teil-/Restlieferungs-, Sperr-, Duplikat- und Rechnungsassertionen unverändert. Kein Eingriff in Buchungslogik, historische Daten oder Produktivdaten. Lokaler Syntaxcheck des geänderten isolierten Methodenausschnitts und zwei Fixture-Prüfungen mit Testdoubles erfolgreich; kein nativer Lauf lokal. Keine Aussage über die noch nicht erreichte Buchung im fehlerhaften Test. Nachgelagerte PostgreSQL-/Mindestbestands-/Aggregationsdiagnosen dieses fehlgeschlagenen Laufs wurden nicht erreicht; frühere Befunde 7 statt 3 und 20 statt 15 bleiben offen. GitHub-API verfügbar, direktes Git und Odoo.sh per DNS nicht erreichbar, Chromium headless gestartet, Navigation ohne DOM-Ergebnis innerhalb 15 s, keine authentifizierte Sitzung, keine Build-ID/Logs; kein lokales Odoo/psql. GitHub-Odoo.sh-Status des Ausgangscommits leer. Offenen PR #1 nicht verändert. Neue native CI, Odoo.sh und GUI/Rollenabnahme noch offen.


## 11.12.2026 – 19.0.5.178.17: bewusst bestätigte Überlieferung im Erfassungsdialog

Ausgangs-SHA `f4c1f55e452c28869f666cb45b2ca388b9a05e8e`. Ausgangs-CI tatsächlich gelesen: [Schnelltests 48708592564](https://github.com/spreyer-prog/sab-p/actions/runs/48708592564) und [Community 48708592602](https://github.com/spreyer-prog/sab-p/actions/runs/48708592602) abgeschlossen/success. 593 isolierte Python-Tests (1 übersprungen), 282 native Tests ohne Failures/Errors, fünf PostgreSQL-Paralleltests erfolgreich. Die korrigierte Dreiartikel-Teil-/Restlieferungsregression und Rollen-/Null-/Überlieferungsablehnung wurden tatsächlich gestartet und liefen fehlerfrei. Separate native Diagnosen weiterhin rot: Aggregation 7 statt 3, Mindestbestand Batch und sequenziell 20 statt 15. Keine vollständige Abnahme.

Neues operatives Teilpaket Punkt 4: je offene Zeile wird eine Übermenge angezeigt und rot hervorgehoben; jede überlieferte Zeile braucht eine explizite Bestätigung. Neue Mengeneingabe setzt die UI-Bestätigung zurück. Ohne Bestätigung, bei vollständig gelieferter Zeile, unzulässiger Einheit, Null-Gesamtmenge oder veraltetem Dialog bleibt die Buchung gesperrt. Die bestehenden Transaktionssperren, native Buchung, Restmengen-/Rechnungsprüfung bleiben aktiv; neue zusätzliche Nachbedingung verhindert Änderung der bestellten Mengen. Erfolgreich gebuchte Überlieferung erhält eine interne Notiz mit Benutzer (nativer Autor), Artikel, offener Menge, gelieferter Menge und Übermenge. Keine Änderung der historischen Belege oder globalen Lagerkonfiguration. Eingeschränkt auf bisherigen einfachen direkten Wareneingang; komplexe Lagerwege, nicht vergleichbare Einheiten und bereits abgeschlossene Positionen werden nicht neu geöffnet. Native Standardmaske selbst nicht geändert.

Lokal 13 isolierte Mengentests am Kandidaten-Funktionskörper erfolgreich (6 neue); Syntax der isolierten Funktion, Tests und neuen Feldmethoden sowie XML-Teilstück geprüft. Zwei neue echte Odoo-Regressionen ergänzt: bestätigte Überlieferung mit Null-Restartikel, unveränderte Bestellmenge, kein Rechnungseintrag, interner Autor, geschlossene Zeile und Restbuchung; projektbezogene Überlieferung mit begrenzter Reservierung, freiem Überschuss, EK/Lagerzuordnung und unveränderter Angebots-/Technikbasis. Native Ausführung des neuen Commits und tatsächliche GUI/Rollenabnahme noch offen.

GitHub-API verfügbar; direkter Checkout nicht möglich (DNS), isolierter SHA-basierter Kandidat. Chromium gestartet, Navigation zur angeforderten Odoo.sh-Branch-URL mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log gelesen. Kein lokales Odoo/PostgreSQL. GitHub-Statusliste für Odoo.sh auf Ausgangs-SHA leer. Bestehenden PR #1 nicht verändert, kein Merge/Force-Push/Produktivzugriff. Nächste Priorität weiterhin operative Mehrfachallokation/Bestellaggregation, Gegenbuchung und native Überlieferungsregression; Mindestbestand und NTG-Zuschlagsregel offen.
