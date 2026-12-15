# Technische Materialmatrix: Mengenänderung mit Vorschau

15.12.2026 – Ausgang `958356f4ec7f4b4db8033bd82919c9d6fbf54dfd`, Modul 19.0.5.178.105, nur agent/leitfaden-gesamtstand.

## Funktion

Aus einer technischen Matrixzelle bzw. der Auswahl mehrerer Zuordnungen ist die bestehende technische Änderungsmaske nun direkt für Mengenänderungen nutzbar. Es handelt sich ausdrücklich um die neue absolute Menge **je ausgewählter Zuordnung**, nicht um eine aufzuteilende Gesamtmenge. Die neue Menge, ein Änderungsgrund und die ausdrückliche Bestätigung sind erforderlich. Keine Nullung, negative/nicht endliche Menge oder unveränderte Wiederholung. Die vorhandene Rolle, serverseitig unveränderliche Auswahl, Sperre/Neulesen der Stücklisten und Audittransaktion werden weiterverwendet. Einkaufspreise, Artikel, andere Schränke und Angebotsbasis bleiben erhalten. Die selektive Vorschau zeigt Kosten je Verteiler und gesamt; unbekannte EK ergeben keine scheinbare Differenz. Der vollständige Angebotsvergleich wird wie bisher nach dem Speichern in der Matrix angezeigt. Keine zweite Stückliste und keine neue Rechtevergabe.

## Abnahme

Synthetischer Fall UV1 sechs Stück zu 10 EUR, UV3 zwei Stück zu 15 EUR; neue Menge acht je Zuordnung: UV1 60 → 80 EUR, UV3 30 → 120 EUR, Auswahl 90 → 200 EUR (+110 EUR). UV2 unverändert. Zehn lokale Methodenausschnitt-Prüfungen inkl. unbekannter EK, optionaler Positionen, gleichnamiger Verteiler, ungültiger Mengen, fehlender Bestätigung/Grund, unveränderter Auswahl und bestehender Aktionen bestanden. Native Regression und drei isolierte Regressionsmethoden ergänzt; Kandidaten-GitHub-CI separat prüfen. Kein lokales Odoo, direkter Git-/DNS-Zugriff blockiert; GitHub-API verfügbar. Chromium erreichbar, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; keine authentifizierte Sitzung/Logs. Ausgangs-CI erfolgreich, separate Aggregationsprobe mit sieben statt drei Zeilen fehlgeschlagen. Keine native Mehrfachaggregation, keine Kundenlieferschein- oder Revisionsabrechnungsabnahme. Bestehender PR #1 nicht gemergt. Keine historische oder produktive Änderung.
