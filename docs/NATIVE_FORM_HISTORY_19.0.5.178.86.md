# Native Formularhistorie ohne seitlichen Chatter – 14.12.2026

Ausgang: 280d7acc42c846c229fb5a323b5f1a525cf666e9, Modul 19.0.5.178.85.
Kandidat: 19.0.5.178.86, ausschließlich agent/leitfaden-gesamtstand.

## Tatsächlicher Befund und Bedienung

Die seit 178.0 aktive Backend-CSS-Regel blendet alle nativen Chatter-Container
mit display:none !important aus. Nachrichten bleiben gespeichert, doch native
Nachrichten-, Aktivitäts- und Anhangsbedienung ist im Formular nicht erreichbar.
Die neue Erweiterung des nativen Odoo-19-FormCompiler fügt einen zunächst
geschlossenen Abschnitt „Historie, Nachrichten und Anhänge“ am Formularende
ein. Beim Öffnen bleibt die Formularbreite gleich; es entsteht keine rechte
Chatter-Spalte. Der native Chatter wird weiterverwendet, inklusive Thread-ID,
Modell, Save-/Reload-Callbacks und Activity-/Attachment-Props. Keine eigenen
RPCs, keine ACL-Änderung, keine Änderungen an Nachrichten oder Buchungen.

Geprüfte Originalquellen: Odoo 19.0
addons/mail/static/src/chatter/web/form_compiler.js und form_renderer.js,
addons/mail/static/src/chatter/web/form_renderer.scss,
addons/web/static/src/views/form/form_compiler.js. Die native COMBO-Variante
erzeugt zwei alternative Chatter-Hooks; der Kandidat behält genau einen
nativen Hook und stellt ihn unterhalb des Formulars bereit. Die native
Anhangsvorschau und die funktionale Angebots-Wiederverwendungsspalte bleiben
unverändert. Unbekannte Compiler-Formen behalten die bisherige CSS-Sperre.
Der Abschnitt bleibt im Druck verborgen. Wie die bisherige globale CSS-Regel
gilt die Funktion für Backend-Formulare mit nativer Chatter-Komponente,
nicht für Portal oder eigenständiges Discuss.

## Tatsächliche Prüfungen

- GitHub-Ausgangs-SHA: Schnelltests 49202048501 und Community 49202048512
  abgeschlossen/success. Gelesene Logs: 1068 Python-Tests (3 übersprungen),
  354 native Odoo-Tests, fünf PostgreSQL-Paralleltests, beide
  Mindestbestandsproben PASS. Die separate Bestellaggregationsdiagnose
  scheitert mit 7 statt 3 Bestellpositionen.
- Kandidat: Node-Syntax, Python-Syntax und vier lokale isolierte Tests
  bestanden. Drei Methoden nutzen wirklich Chromium/Playwright:
  native und COMBO-Compiler-DOMs einschließlich wiederholter Transformation,
  Formulare ohne Sheet/Chatter und unbekannte Layouts, Auf-/Zuklappen bei
  1600 und 720 px, unveränderte Breite, Sichtbarkeit der simulierten nativen
  Bedienelemente, Druckausblendung und unveränderter Discuss-/Projektpositionsbereich.
  Die Odoo-Imports/OWL-Montage und native RPCs sind nicht lokal ausgeführt.
- Der lokale Manifesttest benutzte eine reduzierte Assetliste; Registrierung
  im vollständigen Kandidaten zusätzlich per GitHub-Quickcheck nachweisen.
- Lokale Odoo-/PostgreSQL-Runtime fehlt; DNS für github.com und www.odoo.sh
  nicht verfügbar. GitHub-API authentifiziert erreichbar. Chromium startete,
  Odoo.sh-Navigation ergab ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte
  Sitzung, Build-ID oder install.log/odoo.log aus diesem Lauf. Kein Zugriff
  auf Produktivdaten. Kein vollständiger lokaler Git-Checkout; isolierter
  Dateikandidat auf unveränderlicher Ausgangs-SHA und Git-Tree-Commit
  mit erwarteter Branch-SHA.
- GUI-Rollenabnahme, echte Nachrichten-/Anhangs-/Aktivitätsbedienung,
  Kompilierung des vollständigen Odoo-Asset-Bundles und Kandidaten-CI
  bleiben offen. Keine Behauptung vollständiger Abnahme.

## Nächster operativer Engpass

Die native Bestellaggregation über verschiedene Materialanforderungen benötigt
eine mengenbezogene Mehrfachallokation einschließlich Bestellzeile, Fortschritt,
Wareneingang, Restlieferung und Retoure. Die Diagnose bleibt ausdrücklich offen.
Keine automatische Migration oder Aufweichung der Zuordnungsprüfungen.
