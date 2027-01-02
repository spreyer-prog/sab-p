# Materialworkflow – Entwicklungspaket 19.0.5.118.0

Stand: 07.12.2026. Branch: `agent/leitfaden-gesamtstand`. Ausgangscommit: `e8b894900b1146e9476405471fe1ccba06787f4b`. Keine Produktivfreigabe.

## Verbindlicher Ablauf

**Angebot → Technik bearbeitet und gibt frei → Einkauf bearbeitet und optimiert → Bestellung.**

Die technische Bearbeitung erfolgt an der noch nicht freigegebenen Schrankstückliste. Der Einkaufsdialog bearbeitet danach gezielt die freigegebenen Schrankzuordnungen. Die unveränderlichen Angebots- und Technikdaten bleiben als wirtschaftliche Referenzen erhalten. Einkaufsänderungen erzeugen keine weitere pauschale Technikfreigabe.

## Was dieses Paket ändert

| Bereich | Verhalten |
| --- | --- |
| Technikstand | Erste technische Freigabe speichert Artikel, Mengen, Einheiten und Material-EK je Ursprungsposition. Wiederholte Freigabe überschreibt diesen Stand nicht. |
| Drei Kostenbezüge | Angebot, erste Technikfreigabe und Stand beim Öffnen des aktuellen Einkaufsdialogs bleiben unterscheidbar. Beispiel: Angebot 800, Technik 920, Einkauf 860 ergibt +60 zum Angebot und −60 zur Technik. |
| Einzelpositionen | Ursprünglicher Artikel/Menge/EK und aktuelle Komponente/Menge/EK mit Kostenabweichung. Die Zuordnung benutzt Ursprungspositionen, keine Artikeltextsuche. |
| Entfernte und zusätzliche Positionen | Entfallene Ausgangspositionen bleiben im Kostenvergleich sichtbar. Echte neue Positionen haben eine bekannte Ausgangsbasis null; fehlende historische Snapshots bleiben unbekannt. |
| Schrank und Projekt | Je Schrank Summen und Differenzen; Projektvergleich zählt alle erzeugten Schrankstücklisten des Projekts im gleichen Unternehmen einmal. Beschaffungskopien werden nicht nochmals addiert. |
| Live-Eingabe | Mengen, Produkttausch, Preis, Optional-Kennzeichnung und Entfernen aktualisieren die Vorschau. Ungültige Eingaben werden nicht als vermeintliche Einsparung angezeigt. |
| Lager und Einkauf | Odoo-Bestand, Lagereinheit, interner Bewertungs-EK, Lieferanten-EK und Einkaufsampel sind beim Artikelwechsel sichtbar. Lagerbestand wird nicht als kostenloses Material bewertet. |
| Disposition | Produkt-/Mengen-/Einheiten-/Optionaländerungen geben alte Reservierungen unter der alten Identität frei und disponieren betroffene Anforderungen nach der Einkaufsübergabe sofort neu. Neue Positionen erhalten Anforderungen; entfernte/optionale Positionen werden storniert. |
| Preis- und Notizänderung | Reservierungen und manuell gewählte Bestellmengen bleiben erhalten; unberührte Anforderungen werden nicht neu disponiert. |
| Nachvollziehbarkeit | Technische Entwurfsänderungen sowie Einkaufsänderungen speichern komplette Vorher-/Nachherstände, Kosten, Benutzer, Zeitpunkt, Grund und Revision. Ein technischer Formularspeichervorgang erzeugt eine Revision je geändertem Schrank. |
| Bestellung | Alle nativen Bestelleinstiege sperren die gleichen Aufträge/Anforderungen wie der Materialeditor und laden vor Entscheidungen die aktuellen Werte. Bewusst bestätigter EK null wird nicht stillschweigend durch einen Stammpreis ersetzt. |
| Lieferantenauswahl | Veraltete Lieferantendialoge dürfen keine Preise des vorherigen Produkts auf ein Ersatzprodukt übertragen. Lieferanten-/Preiswechsel bleiben mit Schrank- und Paketkosten sowie Änderungsprotokoll verbunden. |

Der reine Einkaufsbenutzer benötigt keine allgemeinen Verkaufs- oder Fertigungsrechte. Eng begrenzte interne Zugriffe prüfen zugehörigen Auftrag, aktives Unternehmen und vorhandene Fertigungshistorie. Die eigentlichen Einkaufsaktionen laufen unter dem tatsächlichen Benutzer.

## Erhaltene Grenzen

- Die erste technische Freigabe und die ausdrückliche Einkaufsübergabe bleiben erforderlich.
- Gesonderte Artikelampel-/Bestellfreigaben bleiben bestehen.
- Bereits bestellte, kommissionierte oder gebuchte Positionen und Schränke mit Fertigungsauftrag können nicht rückwirkend im Materialdialog überschrieben werden.
- Angebote, Kunden-Verkaufspreise, LV-/NTG-Ursprünge und historische Materialreferenzen werden nicht geändert.
- Optionale Materialkosten stehen separat; sie fließen nicht in die normalen Kostenabweichungen ein. Eine Nullbasis erzeugt keine erfundene Prozentabweichung.
- Alte technische Gesamtsummen können bekannt sein, obwohl damals keine Positionssnapshots gespeichert wurden. In diesem Fall bleibt der Positionsvergleich ausdrücklich unbekannt.

## Verifikation und Abnahme

Abschlussprüfung des Pakets: **101 isolierte Python-Tests**, **8 Node-Tests** und **32 weitere isolierte Frontend-Prüfungen** bestanden. Python-Syntax und `git diff --check` ohne Fehler. Der offizielle Odoo-19-Modullader importiert SAB-P und **31 Abhängigkeiten**; die offizielle Vererbungsfunktion setzt **11 Erweiterungen des Stücklistenformulars** erfolgreich zusammen. Dies prüft die frische Manifest-/Viewreihenfolge, keine zusätzlichen Datenbankansichten oder Feld-/Benutzerregeln.

Die drei fokussierten Odoo-Testdateien enthalten **85 Fälle** (67 Materialworkflow, 2 native Bestellsperren, 16 Lieferantenauswahl). Sie wurden hier **nicht ausgeführt**. Ein grüner isolierter Testlauf ist keine Bestätigung dieser 85 Datenbanktests.

Lokale Befehle:

```bash
python3 -m compileall -q addons/sab_project
python3 -m unittest discover -s addons/sab_project/tools -p 'test_*.py' -v
node addons/sab_project/tools/test_offer_draft_refresh.mjs
node addons/sab_project/tools/test_position_dialog.mjs
git diff --check
```

Die isolierten Berechnungstests prüfen Referenzidentität, bekannte Nullwerte gegen unbekannte Basis, Ergänzungen/Entfall, optionale Kosten, mehrere Schränke, vollständige Vorschau und unveränderte Eingabedaten. Die vorhandenen Odoo-Tests wurden um echte Rollen, initiale Freigabe, entfallene Rückfreigabe, Lager- und Bestellübergänge, Kostenstände, technische Änderungsprotokolle und veraltete Dialoge erweitert. Die Odoo-Tests sind registriert; sie dürfen erst nach tatsächlichem Lauf als bestanden bezeichnet werden.

Der offizielle Odoo-19-Modullader konnte SAB-P und seine Abhängigkeiten importieren. Ein lokaler PostgreSQL-Server ließ sich initialisieren, durfte aber sein Unix-Socket nicht anlegen (`Operation not permitted`). Daher wurde lokal **kein** Registryaufbau, Modulupgrade oder `TransactionCase` ausgeführt. GitHub-Schnelltests und Python-Import bestätigen keine Odoo.sh-Abnahme.

Vor Produktivübernahme: diesen Paketcommit in Odoo.sh installieren/upgraden, vollständige Odoo-Tests ausführen und die Bildschirmabläufe Technik → Einkauf → Lieferantenauswahl → Bestellentwurf mit getrennten Benutzern prüfen. Bestehende Produktivdaten bleiben unberührt.

## Anschließende Arbeit

1. Actions und Odoo.sh zum exakten neuen Commit prüfen; vorhandene Fehler konkret beheben.
2. Praxisabnahme des Kostenvergleichs und der Inline-Bearbeitung in Odoo, einschließlich echter Lagerartikel und verschiedener Einheiten.
3. Die bestehende SAB-Lagerbewegungsauswertung getrennt auf Unternehmens-/Lagerabgrenzung prüfen. Dieses Paket ändert die globale Altbestandslogik nicht. Angezeigter Odoo-Bestand und eine Reservierungszusage sind verschiedene Werte.
4. Offene Mindestbestandsauffüllung bei mehreren Anforderungen, Fertigungsdokumente und weitere priorisierte Leitfadenpunkte als vollständige nächste Pakete fortführen.

Weiterentwicklung ist autorisiert. Keine erneute Bestätigung für jeden Schritt verlangen. Keine Arbeiten auf `main`, keine Produktivdatenbank, kein Merge. Zusammengehörige Änderungen sammeln und nach ausreichender Prüfung gemeinsam pushen.
