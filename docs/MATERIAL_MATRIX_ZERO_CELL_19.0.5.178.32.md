# 19.0.5.178.32 – Material direkt in einen weiteren Verteiler übernehmen

Basis: `7046c071e0150152f4b871ca66aff8715a9bc89f`, ausschließlich `agent/leitfaden-gesamtstand`.

## Ausgangsfehler und Änderung

Der Schnelltest-Workflow 48853499925 ist success. Die tatsächlichen Logs des
Community-Laufs 48853499736, Job 150224972315, melden **1 failed, 0 error(s)
of 296 tests**. TestMaterialControl.test_matrix_cells_open_exact_technical_originals_and_purchasing_dialogs
brach an der ersten Auswahl-Assertion ab: tatsächliche IDs [228, 227, 226],
erwartet [226, 227, 228]. Inhaltlich dieselben drei Verteiler, aber unterschiedliche
ORM-Reihenfolge. Der weitere Verlauf dieser Regression ist damit gerade noch
nicht nachgewiesen. Die Auswahl wird jetzt deterministisch nach ID sortiert,
wie bereits die Verteilerspalten im Auftragsmatrix-Renderer. Test prüft weiterhin
alle IDs, keine gelockerte fachliche Sicherheitsprüfung.

Zusätzlich öffnet die Nullzelle eines bereits im aktuellen Auftrag vorhandenen
Artikels in einem bearbeitbaren Entwurfsverteiler direkt den vorhandenen
technischen Erfassungsdialog. Der exakt angeklickte Verteiler, Artikel,
Einheit und Optional-Kennzeichen werden vorbelegt. Native Produktidentität
hat Vorrang vor Legacy-Alias, bei reinem Legacy-Produkt bleibt dessen Identität
erhalten. Keine Übernahme von Lieferant, Preis, LV, ursprünglicher Menge
oder Ursprungsposition aus einem anderen Verteiler; Menge 1 ist ein änderbarer
Dialogvorschlag. Öffnen/Abbrechen schreibt nichts, erst ausdrückliches Speichern
legt eine normale Materialposition über bestehende ORM-Regeln an. Bestehende
positive Zellen öffnen wie bisher den Editor. Ein bereits vorhandener Artikel
oder ein ausschließlich historischer Artikel wird bei einer veralteten
Add-Aktion abgewiesen; fremde/freigegebene Verteiler und fehlende Rechte ebenfalls.
Keine pauschale Mengenverteilung. Keine neue Materialdatenbank und keine
automatische Bestellung.

## Prüfung und Grenzen

* Lokal Syntax der vollständigen Kandidatenmodelle geprüft und Git-Blob
  mit Repository-Kandidaten verglichen: `ef898b6151cd5c780c2ea9dac31b5ad581fcaac3`
  und `a9b6763858dcd3530712e293471c1e1bf45136f7`.
* Zehn isolierte Tests der tatsächlichen Aktionsmethoden mit Recordset-/ACL-Doubles
  erfolgreich: Reihenfolge, Default-Felder, native/Legacy-Identität, bestehende
  Position, historischer Artikel, fremder und freigegebener Verteiler,
  falsche Einheit, Rolle und verweigerter Lesezugriff.
* Fünf isolierte HTML-Rendererprüfungen erfolgreich (echter Renderer, arithmetische
  Helferausschnitte und Stub für nicht beteiligte Beschaffungsdetails):
  Links, keine historischen Add-Links, Readonly, unveränderter Zelltext und
  Einheit-/Optional-Grenzen.
* Fünf Node-Tests des vollständigen Kandidaten-Widgets und dessen Testdatei
  erfolgreich; Blob-Hashes identisch `8a3aeb9eb1f682c5dd947182669fbccb73fc0ff6`
  und `90f04cf197bf0003c58073ea5218cd78fe468da9`.
* Repository-Rendererregression angepasst; bestehende native Regression um
  tatsächliche Anlage und Entfernung in UV2, stale Add-Abweisung, fehlenden
  Artikel und Originalbasis ergänzt. Vollständige neue native CI und
  tatsächliche Odoo-GUI-/Rollenabnahme nach Veröffentlichung erforderlich.
  Isolierte Tests sind keine Odoo-Laufzeitprüfung.

GitHub-API verfügbar; direkter Git-Checkout und DNS-Auflösung github.com sowie
www.odoo.sh fehlgeschlagen. Chromium 144.0.7559.96 tatsächlich gestartet;
Navigation zur freigegebenen Branch-URL ERR_BLOCKED_BY_ADMINISTRATOR.
Keine authentifizierte Odoo.sh-Sitzung, Build-ID, Installations- oder
Serverprotokolle gelesen. Ausgangs-SHA besitzt keine Combined-Status-Einträge.
Kein lokales Odoo/PostgreSQL. SHA-basierter isolierter Arbeitsstand;
kein Merge, kein Force-Push, kein Produktivzugriff oder historischer Eingriff.

Offen: native Bestellaggregation und Mehrfachallokation, gemeinsame
Mindestbestandsauffüllung, NTG-Zuschlagsdefinition und sichere Preisbindung,
Kundenlieferschein, vollständige Wareneingangs-/Korrekturlogik, Nachtragsrevision
und Abrechnung. Die Matrix bleibt dialogbasiert; keine Inline-Echtzeitbearbeitung
vor dem Speichern oder neue Transaktionsgarantie für parallele Add-Dialoge.
