# Native Materialzuordnung, 19.0.5.178.174

Ausgangspunkt: f0df4f5c5b18ce26369d0905bd344863bd97d51a (.173). 
Dieser Schritt führt eine echte persistierte mengenbezogene Zuordnung für neu
angelegte native Bestellpositionen ein, nicht bereits die Mehrfachaggregation.

- Projektmaterial (Materialbedarf) und expliziter Lagerzusatz (Lieferantenartikel)
  erhalten im nativen Erzeugungspfad jeweils einen privaten Zuordnungssatz.
- Herkunft, Produkt, ursprüngliche Menge/Einheit und aktuelle Menge/Einheit werden
  gespeichert; Mengenänderungen erfolgen im nativen Schreibvorgang unter den
  vorhandenen Bestell-/Positionssperren und im selben Savepoint. Das Modell
  besitzt bewusst keine öffentlichen CRUD-Rechte.
- Die bestehende operative Materialidentitätsprüfung bei Freigabe, Versand,
  Materialanzeige und Wareneingang prüft auch den gespeicherten Zuordnungssatz.
  Eine fehlende oder widersprüchliche Zuordnung ist kein gültiger Materialbezug.
- Die native interne Bestellpositionsliste erhält optional die Prüfkennzeichnung.
- Altpositionen werden weder migriert noch neu zugeordnet. Die bisherige
  Singleton-Abbildung und ihre Sicherungen bleiben erhalten. Die Mengenangabe
  bezeichnet die kommerziell bestellte Menge (einschließlich etwaiger Auffüllung),
  nicht die bereits empfangene, reservierte oder fakturierte Menge.
- Freie Lagerzusätze behalten im bisherigen Konsolidierungspfad die Zuordnung
  der verbleibenden Position; dies ist noch kein vollständiges Mengenänderungsjournal.

## Abnahmegrenze

Sieben isolierte Kandidatentests (synthetische Objekte, tatsächliche
Validierungsfunktionen) und Python-Syntaxprüfung der neuen Dateien erfolgreich.
Native Regressionen für Erzeugung, Mengenänderung, Schreibschutz und fehlende
Zuordnung sind ergänzt; ihr CI-Ergebnis muss am neuen Commit geprüft werden.
Am Ausgangscommit waren Schnelltests und Odoo19-Community-Integration erfolgreich
(1574 Schnelltests, 405 native Tests). Die separaten Aggregationsnachweise
7 statt 3 und 2 statt 1 bleiben rot. Kein authentifizierter Odoo.sh-Zugang,
keine Build-ID und keine Enterprise-Logs in diesem Lauf; Browsernavigation
technisch blockiert. Keine Aussage über eine vollständige Abnahme.

Nächster Schritt: bestehende native Lager-/Retourenpfade, Mindestbestandsrechnung
und Rechnungszuordnung auf mehrere Mengenquellen pro Bestellposition erweitern.
Erst danach die tatsächliche Gruppierung kompatibler Projektmaterialpositionen
aktivieren und beide separaten End-to-End-Nachweise grün abschließen.
Keine historische oder produktive Datenänderung.
