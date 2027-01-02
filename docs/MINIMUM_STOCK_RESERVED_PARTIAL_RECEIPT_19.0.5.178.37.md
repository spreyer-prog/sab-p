# Gemeinsame Mindestbestandsauffüllung bei reservierten Teilzugängen (19.0.5.178.37)

Ausgangs-SHA 6adaffb90232f0440c47300bda6ca8f96b54050f; ausschließlich agent/leitfaden-gesamtstand. Isolierter SHA-basierter Kandidat, kein direkter Git-Checkout. Keine Migration oder historische Buchungsänderung. Keine weitere parallele Entwicklungsautomation aktiv.

## Tatsächlicher Ausgangsnachweis

Schnelltests 48908991218 und Community 48908991208 abgeschlossen/success. Gelesener Community-Job 150419186905: 305/305 reguläre native Tests (einschließlich test_shared_unbound_full_return_requires_real_replacement), fünf PostgreSQL-Paralleltests, beide verpflichtenden Mindestbestandsproben PASS. Aggregation weiterhin ausdrücklich KNOWN_FAIL_7_INSTEAD_OF_3. Odoo.sh-Statusliste leer.

## Funktion und bewusst enge Abgrenzung

Die automatische operative Bestellerzeugung blockierte zuvor jede SAB-P-Lagerhistorie und jeden positiven physischen Bestand. Nun kann der direkte Ein-Lager-Fall mit tatsächlich gebuchtem Teilwareneingang unterstützt werden, solange sämtliche physisch erhaltenen Mengen vollständig für ihre eigenen Bedarfe reserviert sind und die offenen Bewegungen, tatsächlichen Zugänge, Journalidentitäten, Menge, Einheit, Projekt, Schrank, Produkt und Reservierung übereinstimmen. Nur der verbleibende Bedarf und die tatsächlich offene native Menge gehen in die bestehende gemeinsame Auffüllrechnung ein. Kein fiktiver Ersatz, keine doppelte Anrechnung als freie Ware. Abweichende, versteckte, doppelte oder nicht zugeordnete Historie bleibt blockiert. Freier Bestand, projektgebundene Retouren, Kommissionierung, positive ungebundene Lagerbestände und komplexere Lagerwege weiterhin nicht automatisch disponiert. Die normale Picking-Abschlussmethode erwirbt für konfigurierte Artikel zusätzlich den bestehenden Transaktionszaun je Firma und Produkt vor der nativen Buchung. Nicht alle direkten Stock-/Quant-, Bestell- und Legacy-Schreibpfade sind eingebunden; keine Behauptung vollständigen Transaktionsschutzes.

## Prüfungen

Lokal fünf isolierte Prüfungen des neuen Abgleich-Funktionskörpers mit synthetischen Daten und Syntaxprüfung des lokalen Funktions-/Testausschnitts bestanden, einschließlich Mehrfachzugang und sieben negativen Varianten (Doppelung, fehlende Buchung, fehlende Reservierung, falscher physischer Bestand, Freigabe und fremde Ledger-Zugänge). Kein lokaler vollständiger Odoo-/PostgreSQL-Test. Neue native Regression: Bedarf A=6, B=4, Mindestbestand=5; Bestellung A=11, Teilzugang 3 und Reservierung 3, offene Bewegung 8; nicht abgeglichener zusätzlicher Zugang wird zurückgewiesen, danach Bestellung B=4 bei unveränderten ursprünglichen Buchungen und Kostenbasen. Neue Community-Ausführung noch nicht nachgewiesen. Bestehende strikte Mindestbestandsproben unverändert. 

Chromium/Playwright gestartet, Navigation zur angeforderten Odoo.sh-Branch-URL mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. DNS-Auflösung github.com/www.odoo.sh fehlgeschlagen, GitHub-API verfügbar. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Logs. Keine GUI-/Rollenabnahme. Nächster Schritt: tatsächliche neue CI auswerten; vollständige Mehrfachallokation, gebundene Retouren und freier physischer Bestand bleiben offen. Keine vollständige Abnahme.
