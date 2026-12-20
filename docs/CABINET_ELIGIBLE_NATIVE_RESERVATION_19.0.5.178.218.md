# 20.12.2026 – Fertigproduktbestand und native Reservierung (19.0.5.178.218)

Ausgang: `46ea66dfb9ff7aeb685982f8d09d7c502ac1aec5`. Ausschließlich agent/leitfaden-gesamtstand.

## Operative Korrektur – Benutzerpunkt 5

Die bisherige freie Bestandsanzeige schloss fremdes Eigentum aus, zählte aber
verpackte und chargengebundene Quants. Der direkte Lieferprozess akzeptiert
solche Bewegungszeilen nicht. Zudem ließ die native nichtstrikte Odoo-19-Suche
ohne explizite Merkmale auch verpackte oder fremde Ware zu. Der Bestand konnte
deshalb als ausreichend erscheinen, obwohl die tatsächliche Reservierung
zurückgerollt wurde. Der Ausgangscode und die Odoo-19-Hooks wurden gelesen;
keine tatsächliche Reproduktion in einer lokalen Odoo-Datenbank behauptet.

Die Anzeige und die nichtstrikte native Reservierung verwenden dieselbe
Eignungsdomain (firmeneigener interner Lagerort, kein fremder Eigentümer,
keine Charge und kein Paket). Die Erweiterung der nativen Quant-Suche ist
ausschließlich an den gerade vom bestehenden geschützten SAB-P-Pfad
reservierten direkten Fertigprodukt-Move, Cursor, Benutzer, Produkt und
Quelllagerort gebunden. Kein vom Client setzbarer Kontextschalter. Der
Scope wird auch bei Fehlern aufgehoben. Strikte native Quant-Operationen,
normale Lagerbewegungen und Rücknahmen bleiben unverändert. Die bereits
vorhandene exakte Reservierungs- und Buchungsprüfung bleibt aktiv.
Keine automatische Entpackung oder Umlagerung; keine historische Änderung.

## Nachweise / Grenzen

- Ausgangs-SHA: GitHub Schnelltests 50567960217 und Community 50567960260
  abgeschlossen/success. Gelesene Logs: 1845 Python-Tests ausgeführt, 21 JS,
  430 reguläre native Tests ohne Fehler, 8 PostgreSQL-Tests, 4 reale parallele
  ORM-Szenarien, beide Mindestbestandsproben PASS, Materialmatrix-GUI PASS.
  Separate Aggregation weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und
  KNOWN_FAIL_2_INSTEAD_OF_1.
- Lokal sechs isolierte Prüfungen der exakt rekonstruierten neuen
  Methodenkörper (Scope, Rücknahme, strikte Operation, fremder Benutzer/
  Cursor/Produkt/Ort, Fehler-Reset, Domain); alle erfolgreich. Syntax
  dieser Fragmente und Testdatei geprüft. Kein vollständiger lokaler Checkout.
- Native Regression im bestehenden Lieferentwurfs-/Buchungs-/Retourentest:
  zehn ältere verpackte Stück, zehn Stück in fremdem Eigentum, zunächst
  null frei und Reservierung abgewiesen; danach drei lose eigene Stück,
  zwei tatsächlich reservieren ohne Paket/Eigentümer. Restliche native
  Buchungs-, Storno- und Retouren-Assertions bleiben erhalten. Ausführung
  auf dem Kandidaten steht aus.
- Odoo.sh-Navigation mit Chromium/Playwright ERR_BLOCKED_BY_ADMINISTRATOR;
  DNS von github.com und www.odoo.sh fehlgeschlagen. Keine authentifizierte
  Sitzung, Build-ID oder Enterprise-Logs; keine lokale Odoo-/PostgreSQL-Laufzeit.
  GitHub-API verfügbar. Der native 19.0-Quant- und Move-Hook wurde über die
  öffentliche Odoo-Quelle geprüft.

Projektbezogene Mehrfachallokation und revisionsübergreifende Abrechnung
bleiben offen. Keine vollständige Abnahme, kein Merge/Force-Push,
keine Produktivdaten und keine zusätzliche Automation.
