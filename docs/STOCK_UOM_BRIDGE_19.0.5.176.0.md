# Operative Lageranbindung mit Verpackungseinheiten – 10.12.2026

## Ausgangsstand und Zuständigkeit

Ausgangscommit: `6197ec69122927f734a97e4c37b59025e09b0073`, Modul
`19.0.5.175.0`, ausschließlich `agent/leitfaden-gesamtstand`.
Der bisherige parallele Entwicklungsauftrag ist pausiert. Dieses Paket entsteht
in einem eigenen Checkout; Testentwicklung und Laufzeitprüfung sind getrennt,
nur der koordinierende Lauf veröffentlicht den gemeinsamen Stand.

## Fehler und tatsächliche Korrektur

Ein nativer Bestellentwurf kann nach der Bedarfserzeugung auf eine kompatible
Verpackungseinheit umgestellt werden, beispielsweise von sechs Stück zu einem
Sechserpack. Bisher rechnete die Lagerbrücke in die Bestelleinheit um, speicherte
die Zahl aber unter der Bedarfseinheit. Ein Zugang von zwei Stück ergab damit
0,33 mit Kennzeichnung `pcs`; 12,5 Meter einer Zehnmeterrolle wurden als 1,25
Meter geführt. Die reservierte Menge wurde beim Kommissionieren wiederum als
Bestellmenge interpretiert. Auch der Preis je Pack wurde als Stückpreis verwendet.

Die operativen Pfade sind gemeinsam korrigiert:

- Wareneingang und Lieferantenretoure rechnen tatsächliche `stock.move`-Mengen
  in die Einheit der Materialanforderung um.
- Der Netto-EK einschließlich Rabatt wird aus derselben Bestellposition in die
  Bedarfseinheit umgerechnet. 187,50 EUR je Sechserpack mit 20 % Rabatt ergeben
  25 EUR je Stück; zwei gelieferte Stück ergeben 50 EUR Lagerwert.
- Kommissionierung rechnet die reservierte Bedarfsmenge in die native
  Produkt-Lagereinheit um. Sechs reservierte Stück bleiben sechs Stück.
- Projektzuordnungsliste und Druck verwenden zur Menge die passende Bedarfseinheit.
- Unterschiedliche Produkte sowie unpassende Referenzeinheiten oder ungültige
  Umrechnungsfaktoren werden abgewiesen. Odoo 19 rechnet über Faktoren auch ohne
  Prüfung einer gemeinsamen Referenz; deshalb prüft SAB-P die bereits vorhandene
  Einheitenhierarchie ausdrücklich vor Übernahme in das Lagerjournal.

Die Prüfung nutzt den bestehenden Bedarfseinheiten-Resolver und die vorhandene
Referenzhierarchie. Keine zweite Technikfreigabe und keine neue Dispositionsengine.
Originale Angebots- und Technik-Snapshots bleiben unverändert.

## Reproduzierbare Regressionen

`TestSabStandardStockUomBridge` enthält sechs echte Odoo-Tests mit synthetischen
Angeboten, Schrankstückliste, Technikfreigabe, Beschaffungspaket, nativer Bestellung
und Lagerbuchungen:

1. Teilzugang von 2 Stück und Restlieferung von 4 Stück aus einem Sechserpack,
   Rabatt, Lagerwert, Reservierung, Fehlmenge, Zuordnungsliste und Wiederholung.
2. Kommissionierung von 6 Stück, physischer Bestand und Verhinderung einer zweiten
   Kommissionierung derselben Menge.
3. Retoure von 2 Stück: 4 Stück reserviert, 2 Stück Fehlmenge; keine fälschliche
   Erfassung als Fertigungsentnahme.
4. Zehnmeterrolle: 12,5 m Teilzugang, 7,5 m Restzugang, 2,5 m Retoure und 17,5 m
   Kommissionierung mit korrekten Werten und verbleibender Fehlmenge.
5. Kilogramm-Bewegung gegen Stückbedarf: vollständiger Transaktionsrollback.
6. Bewegung eines anderen Artikels: vollständiger Transaktionsrollback.

Alle Fälle prüfen den Erhalt der eingefrorenen Angebots-/Technikwerte. Beim
Teilzugang bleibt die bereits erstellte erste Journalbuchung unverändert.
Odoos native Bestellanzeige kann auf 0,01 Pack runden: nach zwei Stück Retoure
zeigt sie 0,67 Pack. Der Test prüft deshalb zusätzlich den tatsächlichen
nativen Bestand von exakt vier Stück; ein Rückrechnen der Anzeige zu 4,02 Stück
ist kein zulässiger physischer Bestandsnachweis.

Die identischen sechs Tests scheiterten gegen den unveränderten Ausgangsstand
mit **6 Failures, 0 Errors**. Dadurch ist der Fehler vor der Korrektur tatsächlich
reproduziert. Die Testdatei blieb beim Vergleich unverändert (SHA256
`b73674202803528ad43a1bfafe3a5883effa9b6289732a9c6e42dfe7862a5150`).

Prüfstand vor Veröffentlichung:

- 28 gezielte native Odoo-Regressionen einschließlich aller sechs neuen Fälle:
  **0 Failures, 0 Errors**, Exit 0.
- Vollständige aktuelle Community-Auswahl: **239 Tests in 23 Klassen,
  0 Failures, 0 Errors**, Exit 0. Der separate Logprüfer bestätigt alle
  239 erwarteten Methodenstarts und endet ebenfalls mit Exit 0.
- Eigene synthetische Datenbank, Odoo 19 Community, Python 3.12.16 und
  PostgreSQL 16.2; erfolgreiche Modulaktualisierung auf `19.0.5.176.0`.
  Die Testquellen blieben während des Laufs unverändert; die eigene lokale
  Datenbankinstanz wurde anschließend sauber beendet.
- Syntax aller 335 Python-/139 XML-Dateien und 130 Manifest-Datenverweise geprüft;
  **464 isolierte Python-Tests und 65 JavaScript-Prüfungen** bestanden.
- Die beiden bekannten lokalen Warnungen betreffen private Modelle ohne
  öffentliche ACL und einen Übersetzungskontext. Keine ERROR-/CRITICAL-Zeile
  im erfolgreichen vollständigen Lauf. Keine Behauptung einer warnungsfreien
  oder bereits erfolgten Odoo.sh-Abnahme des neuen Commits.

Die CI-Auswahl und der Vollständigkeitsprüfer verlangen zusätzlich zur neuen
Klasse die bestehenden nativen Kommissionierungs- und Retourentests. Die Auswahl
umfasst jetzt **239 ausdrücklich erwartete Testmethoden in 23 Klassen**.

## Odoo.sh und automatisierte Ausführung

Direkt im angemeldeten Browser geprüft: Entwicklungsbuild **43713455** auf
Ausgangs-SHA `6197ec69`, Oberfläche **Warning**. `install.log` meldet am
10.12.2026 um 05:03:27 Uhr MEZ **0 failed, 0 error(s) of 518 tests**.
Das gelesene Serverprotokoll `odoo.log` bis 05:55:34 Uhr MEZ enthält keine
WARNING-, ERROR- oder CRITICAL-Zeile. Die Warnungen des Installationslaufs
betreffen unter anderem Übersetzungskontext und private Modelle ohne öffentliche
ACL; daraus folgt keine Freigabe zur Erweiterung dieser Rechte.

Der erste tatsächlich zeitgesteuerte Lauf der neuen stündlichen Automation
(geplant 05:47 Uhr MEZ, abgeschlossen 05:53 Uhr MEZ) konnte GitHub und die
GitHub-Testprotokolle lesen, hatte aber **keinen nutzbaren authentifizierten
Odoo.sh-Browserzugriff**. Der erfolgreiche Zugriff im interaktiven Chat ist daher
ausdrücklich kein Nachweis für die Automation. Eine fehlende Browsersitzung muss
in späteren Läufen konkret berichtet werden; sichere unabhängige Entwicklung
und Tests werden fortgesetzt. Zugangsdaten werden nicht in Dateien abgelegt.

## Abnahmegrenzen und nächste Arbeit

Die Korrektur betrifft neue Buchungen. Bereits falsch gebuchte Mengen oder
Bewertungen werden nicht automatisch repariert. Ihre Abstimmung benötigt einen
gesondert geprüften, nachvollziehbaren Korrekturablauf. Dieses Paket enthält weder
eine Datenmigration noch eine Änderung historischer Bestell- oder Lagerwerte.

Die gemeinsame Mindestbestandsauffüllung je Firma/Lager/Produkt bleibt operativ
offen. Vorbereitete Planungs-, Sperr- und Nachweisbausteine sind bereits vorhanden;
der nächste Schritt ist ihre geprüfte Anbindung an einen zusammenhängenden
Bestellvorgang. Dabei tatsächliche Lagerbewegungen verwenden, keine gerundeten
Bestellanzeigen als physischen Bestand interpretieren. Die offene doppelte
Auffüllung darf nicht als gelöst gemeldet werden.

Neue GitHub- und Odoo.sh-Ergebnisse müssen der veröffentlichten neuen SHA
zugeordnet werden. Der Nachweis der Ausgangs-SHA gilt nicht für das neue Paket.
