# SAB-P 19.0.5.178.81 – Schutz der Lagerhistorie beim Upgrade

### 13.12.2026 – 19.0.5.178.81: Keine stille Lagerhistorienkorrektur bei Modulupgrade

Ausgang 178.80 (2c62d29fb69edf7dc04d71f7feffb5c179b1cd0a): Schnelltests 49168696404 und Community 49168697092 success; gelesene Logs 1025/1028 Python (3 übersprungen), 349 native Tests, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Aggregation weiterhin 7 statt 3. Der tatsächlich vorhandene stock.move.init-Hook schrieb bei Registry-Initialisierung fehlende Zuordnungen aus dem heutigen Bestellbedarf ohne Status-/Firmengrenze nach. Dieser automatische Schreibpfad entfällt. Neue Bewegungen behalten ihre vorhandenen Vorbereitungs-/Split-Hooks; unklare Altdaten werden nicht automatisch repariert. Zwei isolierte lokale Methodenausschnitt-Prüfungen (Ausgangs-SQL und Kandidat ohne SQL) erfolgreich; echte synthetische Odoo-Regression für abgeschlossene und offene Restbewegung ergänzt, Kandidaten-CI noch offen. Keine historische oder produktive Datenänderung durch diesen Lauf. Siehe [Nachweis](docs/STOCK_MOVE_UPGRADE_HISTORY_GUARD_19.0.5.178.81.md).

## Fachliche Grenze

Der alte SQL-Hook hatte weder eine Status- noch eine Firmengrenze. Er hätte bei fehlender Bedarfs-, Projekt- oder Paketzuordnung die vier Zuordnungsfelder auch an erledigten Bewegungen neu belegt. Das ist eine konkret im Quellcode bestätigte Gefahr, kein Beweis, dass bestehende produktive Datensätze falsch sind. Kein automatischer Backfill, auch nicht für offene Altbewegungen. Die bereits vorhandene direkte Wareneingangsprüfung sperrt widersprüchliche Zuordnungen. Eine explizite, berechtigte und separat getestete Korrekturentscheidung bleibt erforderlich. Native Regression verwendet nur zwei synthetische Bewegungen im isolierten CI-Testfall; keine produktive SQL-Ausführung.

## Arbeitsumgebung und Abnahme

GitHub-API authentifiziert verfügbar. Git-Checkout scheitert an DNS, Odoo lokal nicht installiert. Chromium/Playwright gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Build-/Logsicht. SHA-basierte isolierte Bearbeitung, kein Merge/Force-Push, keine Produktivdaten. Lokaler Test hat die exakten alten und neuen init-Methodenkörper separat ausgeführt, nicht die gesamte Odoo-Installation. Native Kandidaten-CI, GUI und Odoo.sh noch nicht bestätigt. Keine vollständige Abnahme; native Aggregation, revisionsübergreifende Abrechnung und Kundenlieferscheine bleiben offen.
