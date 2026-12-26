# Nativer Bestellpositionsabgleich – 10.12.2026

## Ausgangsstand und fachlicher Zweck

Version `19.0.5.177.0`, ausschließlich `agent/leitfaden-gesamtstand`, auf
`e568fba2b9a6189dfa2d5cd24c2b919acf111938` (`19.0.5.176.0`). Die Änderungen des
parallel arbeitenden Chats zu Verpackungseinheiten bleiben vollständig erhalten.

Paket 175 konnte bereits übergebene historische Bewegungswerte rechnerisch
abgleichen. Es fehlte die tatsächliche, vollständige und berechtigungsgeprüfte
Ermittlung aus Odoos nativen Bestell- und Lagerdatensätzen. Dieser Adapter
schließt diese Lücke, bevor Historie später in die gemeinsame Disposition
einfließt. Eine gelieferte Bestellmenge allein beweist weder heutigen freien
Bestand noch die Erfüllung eines bestimmten Projektbedarfs.

## Verhalten und Grenzen

`read_bound_native_receipt_history(warehouse, line)` liest eine bestätigte native
Bestellposition in einem ausdrücklich ausgewählten Einstufenlager. Die Funktion
liefert Firmen-/Lager-/Produkt-/Einheitenbezug, Bestell- und Positionsidentität,
die unveränderlichen Bewegungswerte sowie den bestehenden rechnerischen Abgleich.
Sie ist eine private Python-Funktion ohne öffentliches Modell/RPC und wird
in diesem Paket ausschließlich aus Tests aufgerufen.

- Gebuchte Zugänge und Rückgaben verwenden die tatsächliche Bewegungsmenge.
  Offene eingehende Bewegungen verwenden ihre geplante Restmenge; stornierte
  Bewegungen bleiben als Nachweis erhalten und liefern keine künftige Deckung.
- Rückgaben werden auch rückwärts über `origin_returned_move_id` gefunden,
  wenn ihr eigener `purchase_line_id` fehlt. Jede Identität wird einmal erfasst.
- Mengen werden mit geprüften Referenzeinheiten und exakten rationalen Faktoren
  auf die Produkt-Lagereinheit normiert. Ein Packpreis oder eine gerundete
  Bestellanzeige ist kein physischer Mengenbeleg.
- Die physische Nettoempfangsmenge muss mit dem kaufmännischen `qty_received`
  übereinstimmen. Eine Abweichung wird ausdrücklich abgewiesen; sie wird weder
  stillschweigend korrigiert noch als freier Bestand interpretiert.
- Normale native Bestellungen sind ohne SAB-P-Verknüpfung lesbar. Firma,
  Lagerortbaum, Vorgangsart, Produkt, Einheiten und Lieferantenort werden geprüft.
- Geschäftsdaten werden ausschließlich mit Benutzerrechten gelesen. Eng
  begrenzte erhöhte Zählabfragen prüfen nur, ob Record Rules Teile der Historie
  oder des Lagerortbaums verbergen. Verdeckte Inhalte werden nicht zurückgegeben.
- Nicht unterstützte Mehrstufenwege, Fremdeigentum, Ausschuss, fremde Produkte,
  offene Rückgaben, Rückgabe-von-Rückgabe und weitere Bewegungsketten werden
  abgewiesen. Auch archivierte oder nachträglich unpassend konfigurierte
  Historie erhält keinen pauschalen Vertrauensvorschuss.
- Ein `accrual_entry_date` im Kontext wird vor Empfangsmengen- und
  Historienabfragen abgewiesen. Eine buchhalterische Stichtagsberechnung darf
  nicht die aktuelle vollständige Empfangshistorie ersetzen.

Der Adapter schreibt keine Bestellung, Lagerbewegung, Reservierung, Bewertung
oder SAB-P-Journalzeile. Er entscheidet nicht über Bedarfserfüllung und besitzt
noch keine gemeinsame Transaktionssperre. Die Original-Angebotsbasis und der
Technikstand werden durch dieses Paket nicht verändert.

**Bewusste Einschränkung:** Odoos kaufmännische Anzeige kann Packmengen runden.
Beispielsweise entsprechen vier Stück physischer Bestand nicht zwingend exakt
einer Anzeige von 0,67 Sechserpack. Ebenso kann eine Rückgabe ohne
Erstattungsanpassung den kaufmännischen Empfangswert unverändert lassen. Solche
Abweichungen werden derzeit abgewiesen. Das ist keine Fehlmengenfreigabe und
keine Berechtigung, historische Mengen automatisch umzuschreiben.

## Regressionen und tatsächlich ausgeführte Prüfungen

25 isolierte Adaptertests decken Mengen, Einheiten, Rückverknüpfungen,
Vollständigkeit, Rechte, Lager-/Firmenabgrenzung und sichere Ablehnung ab.
Die Doubles unterscheiden sichtbare Suchergebnisse und erhöhte Zählabfragen;
erhöhte Geschäftsdatenabfragen und Schreibversuche sind nicht zugelassen.

Neun echte Odoo-Tests in `TestSabMinimumStockBoundReceiptAdapter` verwenden
synthetische native Bestellungen und Lagerbewegungen:

1. Teilzugang und stornierter Rückstand bei unveränderten Geschäftsdaten.
2. Rückgabe und ausdrücklich erzeugte Ersatzbewegung als künftiger Zugang.
3. Rückgabe ohne Bestellpositionslink und Ablehnung einer Empfangsabweichung.
4. Rückgabe ohne kaufmännische Erstattungsanpassung.
5. Offene Rückgabe und Rückgabe einer Rückgabe.
6. Kompatible Bestell-Verpackungseinheit und exakte Produktreferenzmenge.
7. Durch Record Rule verborgene, unverknüpfte Rückgabe.
8. Datierter Buchhaltungskontext vor der aktuellen Historienabfrage.
9. Fremdes Lager und fremde Firma.

Die Adapteraufrufe verwenden eine reguläre Einkaufs-/Lagerbenutzerrolle.
Vergleiche vor und nach dem Aufruf sichern Bestellung, Positionen, Bewegungen,
Bewegungszeilen, Quants und Anzahl der SAB-P-Journalzeilen gegen Änderungen.

Tatsächlicher lokaler Prüfabschluss:

| Prüfung | Ergebnis |
| --- | --- |
| Isolierte Python-Suite | 489 Tests erfolgreich, davon 25 neue Adaptertests |
| Python-/XML-Syntax | 338 Python-Dateien und 139 XML-Dateien erfolgreich |
| Manifest-Datenverweise | Alle 130 vorhanden |
| Vollständiges echtes Odoo-Upgrade | 248 Tests in 24 Klassen, 0 Failures, 0 Errors |
| Testvollständigkeit | Alle 248 unterschiedlichen erwarteten Methoden gestartet |
| Odoo und Logprüfer | Beide Exitcode 0 |
| Installierter Endstand | `sab_project` `19.0.5.177.0`, `installed`, lesend bestätigt |
| Quellen während des Laufs | Alle 497 Addondateien unverändert |

Eigene synthetische Datenbank, Odoo-19-Community-Quellstand
`18c56866f92a529afb278aa2bee118dab8f14f6a`. Test-HTTP ausschließlich lokal,
SMTP auf lokalen Testport begrenzt, Cron deaktiviert; eigene PostgreSQL-Instanz
anschließend beendet. Kein Zugriff auf produktive oder fremde Testdatenbanken.
Die anfängliche lokale Datenbankanlage meldete die fehlende Erweiterung
`pg_trgm`; der erfolgreiche vollständige Upgrade-Lauf enthält keine
ERROR-/CRITICAL-Zeile. Private ACL- und Übersetzungswarnungen werden nicht durch
zusätzliche Benutzerrechte kaschiert.

Die neue Klasse ist importiert und im verbindlichen CI-Logprüfer enthalten.
Die vollständige Community-Auswahl wächst von 239 auf 248 Testmethoden.
GitHub CI und Odoo.sh des neuen Commits sind nach Veröffentlichung getrennt
zu prüfen. Der bereits direkt bestätigte Odoo.sh-Build der Basis 176
(43715512, 524 Tests ohne Fehler, Oberfläche Warning) ersetzt diesen Nachweis
nicht. Siehe [Buildstatus](BUILD_STATUS.md).

## Nächster konkreter Schritt

Den jetzt mit echter Odoo-Historie geprüften Abgleich mit vollständigen aktuellen
Bedarfen, nativen Reservierungen und dem unveränderten SAB-P-Lagerjournal in
einer gemeinsamen gesperrten Dispositionsaktion verbinden. Dabei bereits
gelieferte, aber noch nicht kommissionierte Mengen eindeutig zuordnen und
projektgebundene Mengen nur einmal berücksichtigen. Erst danach die gemeinsame
Mindestbestandsauffüllung mit ausdrücklicher Benutzerentscheidung aktivieren
und gleichzeitige Bestellvorgänge nachweisen.

Keine automatische Historienreparatur, kein Merge nach `main` und keine
Produktivänderung durch dieses Paket.
