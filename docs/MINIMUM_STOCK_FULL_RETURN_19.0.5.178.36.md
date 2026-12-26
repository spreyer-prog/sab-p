# Gemeinsame Mindestbestandsplanung – vollständige native Retoure (19.0.5.178.36)

12.12.2026. Ausgangs-SHA cdc30d06c52b8a19cbd19637f4076ac557f7d6ab; ausschließlich agent/leitfaden-gesamtstand. SHA-basierter Arbeitsstand, kein direkter Git-Checkout verfügbar. Keine historische oder produktive Datenänderung.

## Tatsächlich gelesener Ausgangsnachweis

GitHub Schnelltests 48902845424 und Community 48902845339 abgeschlossen/success. Protokoll des Community-Jobs 150398033496: 0 failures, 0 errors, 304 Tests; 5 PostgreSQL-Tests. Beide separaten Sollproben zur gemeinsamen Mindestbestandsauffüllung melden PASS (Batch und aufeinanderfolgende RFQs), 0 failed, 0 errors of 2. Die Aggregationsprobe meldet ausdrücklich KNOWN_FAIL_7_INSTEAD_OF_3; keine Gesamtfreigabe. Python-Log: 681 ausgeführte Tests inkl. ggf. übersprungener Fälle; JS-Log: isolierte Dialogprüfungen. Kein Odoo.sh-Nachweis.

## Änderung

Vorher blockierte der operative Erzeugungspfad auch vollständig rückabgewickelte, nicht bedarfgebundene normale native Lieferantenbestellungen mit Nettoliefermenge null. Jetzt kann unter den unveränderten engen Vorbedingungen (ein direktes Lager, keinerlei physischer Bestand/Reservierung/SAB-P-Lagerhistorie, vollständige sichtbare Referenzhistorie) eine solche Bestellung berücksichtigt werden. Ausschließlich tatsächlich vorhandene offene Ersatzbewegungen zählen. Eine Retoure ohne Ersatzbewegung, positive Nettoliefermenge, überzählige Bewegung, fremder Umfang oder bedarfgebundene gebuchte Historie bleiben gesperrt. Kein Erzeugen einer Ersatzbewegung durch den Planer. Keine Erweiterung des Zugriffs oder Rechenänderung am Angebots-/Technik-EK. Normale Teilwareneingänge mit vorhandenem Bestand und SAB-P-Projektretouren sind weiterhin nicht operativ gemeinsam disponierbar. Der Transaktionsschutz umfasst nicht alle fremden nativen und Legacy-Schreibpfade.

Die beiden nun bestandenen Mindestbestandsproben bleiben separate echte Odoo-Tests, müssen aber durch --require-pass ab diesem Paket beide erfolgreich sein. Der bekannte Fehler 20 statt 15 darf den Workflow nicht mehr erfolgreich abschließen. Aggregationsprobe bleibt unverändert ausdrücklich offen.

## Prüfungen

Lokal 5 isolierte Prüfungen des neuen Funktionskörpers mit synthetischen Historientupeln und 2 Prüfungen des neuen CI-Gates einschließlich CLI-Exitcode bestanden; Python-Syntax dieser lokalen Kandidatenausschnitte und des Checkers erfolgreich. Nicht das gesamte Modul lokal getestet. Native Regression ergänzt: normale Bestellung 5, voller Eingang, volle Retoure, kein Ersatz -> automatische Planung abgewiesen; ausdrücklich vorhandene Ersatzbewegung 5 -> neue Projektbestellungen 6+4 ohne doppelte Auffüllung; alte Bewegungen unverändert. Native Ausführung des Kandidaten noch nicht nachgewiesen. Neue CI separat prüfen.

Chromium/Playwright tatsächlich gestartet; Odoo.sh-URL des Entwicklungsbranchs mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen; DNS-Auflösung github.com/www.odoo.sh nicht verfügbar. GitHub-Schnittstelle funktionsfähig. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Protokolle gelesen. Keine GUI-/Rollen-Gesamtabnahme.

Nächster Schritt: tatsächliche native Regression auswerten, danach Bestands-/Reservierungsabgleich für gebundene Teilwareneingänge und Retouren sowie Bestellaggregation (mengenbezogene Zuordnungen) weiter integrieren. Keine vollständige Abnahme.
