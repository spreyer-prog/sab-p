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
