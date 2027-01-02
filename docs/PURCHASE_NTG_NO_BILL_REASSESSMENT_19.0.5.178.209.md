# NTG: erneute dokumentierte Nichtabrechnungsentscheidung — 19.12.2026
Version 19.0.5.178.209, Ausgangs-HEAD 7c2da7c47d9655bd1e9ef84edcba9e6410ee797b.

## Operative Änderung
Bei einer bereits entschiedenen Nichtabrechnung eines technischen NTG-Entwurfs, deren Materialstand inzwischen abweicht, gab es bislang eine erneute Abrechnungssperre, aber keinen eigenen dokumentierten Weg zur erneuten Entscheidung. Im bestehenden Bereich Technische Nachträge können Vertriebsleiter oder Administratoren eine neue Begründung speichern und „Erneut entscheiden: nicht abrechnen“ ausführen. Die Begründung wird serverseitig an den dabei vorliegenden Materialsnapshot gebunden. Vor der Entscheidung werden die bestehenden Auftrags-, Abrechnungs- und Materialzeilensperren sowie die Identitäts- und Konsistenzprüfung erneut angewendet. Ein inzwischen abweichender Stand erfordert erneute Prüfung und Speicherung der Begründung. Die erste Entscheidung bleibt unverändert; jede weitere wird mit Materialsnapshot, Begründung, Benutzer und Zeit angehängt. Wiederholung bei bereits gültiger Entscheidung erzeugt keinen weiteren Eintrag. Direkte Schreibzugriffe auf Nachweisfelder bleiben gesperrt. Die Anzeige und Abrechnungsprüfung berücksichtigen den zuletzt gültigen Stand.

Keine automatische Rechnungsstellung, Vertragsänderung, Umklassifizierung zur Abrechnung oder Änderung historischer Bestellungen, Mengen oder Lagerbewegungen. Die verbindliche Abrechnung beauftragter NTG über mehrere Revisionen ist damit nicht gelöst.

## Nachweise
Ausgangscommit .208: GitHub Schnelltests 50514091998 und Community 50514092005 erfolgreich. Tatsächlich gelesene Logs: 1773 Python-Prüfungen, 21 JavaScript-Prüfungen, 424 native Odoo-Tests, 8 PostgreSQL-Prüfungen sowie beide Mindestbestandsprüfungen erfolgreich. Die getrennten Aggregationsdiagnosen melden weiterhin 7 statt 3 und 2 statt 1 Positionen.

Lokal: 23/23 isolierte Prüfungen (9 neue Historienprüfungen, 14 Prüfungen der Entscheidungslogik, davon bestehende Regressionen); Python-Syntaxprüfung der lokal rekonstruierten Modellabschnitte und Hilfs-/Testdateien erfolgreich. Die beiden Testdateien und neue Historien-Hilfsdatei wurden anhand ihrer Git-Blob-SHAs abgeglichen. Kein vollständiger lokaler Odoo-Test. Bestehende native Testmethode test_native_purchase_extra_ntg_review_workflow erweitert: abweichender synthetischer Materialtext, Rollen, fehlende/veraltete Begründung, erneute Entscheidung, unveränderter Erstnachweis, Wiederholung und geschützte Felder. Kandidaten-CI und GUI-Abnahme noch nicht nachgewiesen.

## Arbeitsumgebung und Grenzen
GitHub-API funktionsfähig, direkter Git-Checkout und DNS-Auflösung fehlgeschlagen. Isolierter SHA-basierter Arbeitsstand. Chromium/Playwright gestartet, Odoo.sh-Navigation auf den Entwicklungsbranch mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Installations-/Serverprotokolle verfügbar. Keine lokale Odoo-/PostgreSQL-Laufzeit. Kein Produktivzugriff, kein Merge, keine Änderung an main, keine zusätzliche Automation. Vor Veröffentlichung erwarteten HEAD erneut prüfen; ausschließlich Fast-forward.

## Nächster Schritt
Native CI für diesen Commit prüfen. Danach native projektbezogene Mehrfachallokation gemeinsam mit Bestellerzeugung, Mengenverteilung, Wareneingang, Retouren und Projektkosten bearbeiten; die vorhandenen Singleton-Invarianten dürfen nicht isoliert aufgehoben werden. Die beiden Aggregations-Abnahmefälle bleiben offen. Enterprise-/GUI-Gesamtabnahme bleibt offen.
