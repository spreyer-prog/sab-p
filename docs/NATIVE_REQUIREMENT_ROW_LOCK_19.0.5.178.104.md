# Native Bestellerzeugung: Bedarfsidentität zwischen Bestellköpfen sperren

14.12.2026. Ausgang `b1f113ede84baa676a2ac09baac1d01e089f5604`, 19.0.5.178.103. Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand.

## Befund und Korrektur

Die vorhandene native create-Sperre prüft Doppelverknüpfungen, sperrte am direkten Einstieg aber nur die Bestellköpfe. Zwei verschiedene RFQ-Köpfe teilen diese Sperre nicht. Der normale Materialworkflow sperrt die Bedarfszeilen bereits früher; für direkt erzeugte native Bestellpositionen fehlt diese ausdrückliche Synchronisierung vor dem Duplikatabgleich. Dies ist ein Quellcodebefund, kein nachgewiesener historischer Doppelbestellfall.

Der native create-Einstieg sperrt jetzt nach Leserechteprüfung die exakt ausgewählten Materialbedarfszeilen in ID-Reihenfolge mit FOR UPDATE NOWAIT. Eine konkurrierende Sperre oder nicht mehr vorhandene ID bricht den gesamten Vorgang vor der Duplikatsuche und Positionsanlage ab. NOWAIT verhindert Warten in umgekehrter Sperrreihenfolge zum normalen Materialworkflow; Datenbank-Serialisierungsfehler bleiben der Transaktionswiederholung überlassen. Die inverse Zuordnung wird unter der Sperre aktualisiert gelesen. Bestehende Duplikat-, Rollen- und Zuordnungsprüfungen bleiben wirksam. Freie Lagerartikel, normale ungebundene Bestellungen, Mengen, Preise, historische Buchungen und EK-Referenzen bleiben unverändert.

## Nachweise und Grenzen

Ausgangs-CI: Schnelltests 49401271148 und Community 49401271201 abgeschlossen/success. Gelesene Python-Logs: 1172 Tests einschließlich 6 übersprungener Fälle; 365 native Odoo-Tests, 5 PostgreSQL-Prüfungen und 2 Mindestbestandsprüfungen bestanden. Separate Aggregationsprobe bestätigt E2E-Marker für Wareneingang/Retoure/Wiederherstellung/Rechnung, danach 7 statt 3 native Zeilen. Kein Odoo.sh-Status.

Lokal: acht neue isolierte Prüfungen am tatsächlichen Kandidatenmethodenkörper mit Modelldoppeln erfolgreich (Ausgang: vier Fehlschläge und ein Fehler), 14 vorhandene Guard-Regressionen mit angepasstem Testcursor erfolgreich; Python-Syntax dieser drei Dateien geprüft. Eine zusätzliche native Regression für zwei Bestellköpfe und unterschiedliche Bedarfe ergänzt, nicht lokal ausgeführt. Lokale Datenbank, Odoo und psycopg2 fehlen. Direkter Git-/Odoo.sh-DNS-Zugriff fehlgeschlagen; Chromium via Playwright startbar, Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung oder Enterprise-Logs. GitHub-API verfügbar; alte parallele Entwicklungsautomation pausiert. Kein vollständiger Checkout; SHA-basierter isolierter Kandidat. Kein Merge oder historische Datenänderung.

Dies ist eine operative Absicherung gegen konkurrierende Bedarfserzeugung, keine Mehrfachallokation und kein nachgewiesener PostgreSQL-Paralleltest des neuen Guards. Native Kandidaten-CI, echte Paralleltransaktionen und Enterprise-/GUI-Abnahme bleiben offen. Die projektübergreifende 7→3-Aggregation ist weiterhin nicht implementiert.
