# Schreibschutz nativer Bedarfsidentität – 19.0.5.177.4

Ausgangs-SHA: 33e98801dc192d635851f1d14b84e501179b4704. Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand.

Der native Bridge-Code hält den Rücklink des Materialbedarfs beim create/unlink nach. Der bisherige write-Guard akzeptiert jedoch eine andere Bedarfsidentität innerhalb derselben SAB-P-Bestellung, auch Entfernen und nachträgliches Anhängen an manuelle Positionen. Damit können Vorwärts- und Rücklink auseinanderfallen. Der bestehende Guard weist tatsächliche Identitätsänderungen nun nach seinem bereits vorhandenen Sperr- und Zugriffscheck vor dem ORM-write zurück. Ein idempotentes Schreiben und bisher erlaubte Kopfwechsel bleiben zulässig. Keine automatischen Änderungen bestehender Daten; eine künftige aggregierte Bestellposition benötigt eine gesondert geprüfte Mehrfachzuordnung, nicht das Umschreiben dieses Felds.

## Tatsächlich geprüft

- Ausgangs-GitHub-Schnelltests [48509201234](https://github.com/spreyer-prog/sab-p/actions/runs/48509201234) und Community [48509201324](https://github.com/spreyer-prog/sab-p/actions/runs/48509201324) erfolgreich. Gelesene Logs: 513 Python-Tests, 260 reguläre Odoo-Tests, fünf PostgreSQL-Paralleltests; beide neuen nativen Anlage-Guard-Tests gestartet. Separate Mindestbestandsdiagnose: beide Tests fehlgeschlagen (KNOWN_FAIL_20_INSTEAD_OF_15), kein fachlicher Erfolg.
- Lokal: Git-Blob des ursprünglichen Guards stimmt mit der Remote-Datei überein (178b631d97fecbeab693a4806f31cb5428dc095f). Elf isolierte Ausführungen mit ORM-Doubles, fünf erwartete Fehler auf Ausgangsstand, elf erfolgreich auf Kandidat. Kandidaten-Blob a9da7c67bc46598f24b2670056f269163b338918. Syntax des vollständigen Guards und der ergänzten Testmethoden erfolgreich. Die drei isolierten Testmethoden und zwei nativen Regressionen werden in vorhandene Testdateien übernommen. Neue native CI-Ausführung noch nicht nachgewiesen.
- Odoo.sh: kein authentifizierter Browser in dieser Umgebung; Playwright-Chromium-Executable fehlt, direkter Zugriff scheitert an DNS. Übermittelter Logauszug Build 43729803 meldet 542 Tests ohne Fehler, aber ohne Commit-Zuordnung und ohne Nachweis der beiden Mindestbestands-Solltests. Kein Live-Status und kein neuer Serverlog verifiziert.

## Grenzen und Übergabe

Keine Änderung der operativen Mengenlogik, der Kostenreferenzen, historischer Buchungen oder Produktivdaten. Keine UI-/Gruppierungsänderung vor Abschluss der laufenden Nutzersammlung. Der native Code erzeugt derzeit je Materialbedarf eine Bestellposition und hält nur eine Many2one-Bedarfszuordnung pro Position; bestehende Zusammenführung bewegt Zeilen, statt Mengen zu aggregieren. Das ist bei der späteren Gruppierung zusammen mit Wareneingang, Retouren, Ampel und EK zu berücksichtigen. Keine Freigabe zur Produktion. Gemeinsame Mindestbestandsauffüllung bleibt separat offen.
