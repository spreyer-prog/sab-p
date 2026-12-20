# 20.12.2026 – Operative Sammelergänzung: Übersetzungsfunktion (19.0.5.178.230)

Basis: `dd50b3a956960e393c3eb0fbf25b9312b6d6b968`, Modul 19.0.5.178.229, ausschließlich agent/leitfaden-gesamtstand.

## Nachgewiesener Ausgangsfehler
- [Schnelltests 50653612525](https://github.com/spreyer-prog/sab-p/actions/runs/50653612525) success; tatsächliche Joblogs: 1925 Python-Tests OK, 21 JS-Tests bestanden.
- [Community 50653612549](https://github.com/spreyer-prog/sab-p/actions/runs/50653612549) failure; Job 156300505410: 0 failed, 2 error(s) of 436 tests. Die beiden neuen nativen Sammelergänzungstests scheitern in action_apply: TypeError: 'float' object is not callable (Bestätigungsprüfung) und UnboundLocalError: cannot access local variable '_' (Auswahlprüfung). Die nachgelagerten Integrationsproben/GUI wurden in diesem Lauf wegen des Fehlers nicht erreicht. Frühere Aggregationsbefunde sind kein aktueller Testnachweis.
- Ursache: lokale Tupelzuweisung an '_' überschattet die importierte Odoo-Übersetzungsfunktion im gesamten Methodenkörper. Auch der gültige Audit-/Anlagepfad ist betroffen.

## Korrektur und Tests
Die operative Aktion Material mehreren Verteilern hinzufügen verwendet nun einen anderen Namen für den unbenutzten Einzelkostenwert. Die bestehenden Rollen-, Revisions-, Mengen-, Preis-, Audit-, Transaktions- und Wiederholungsschutzprüfungen bleiben unverändert. Keine Änderung der nativen Tests oder ihrer Sollwerte.
Drei neue isolierte Regressionen führen den tatsächlichen action_apply-Methodenkörper mit synthetischen Recordset-/Transaktionsdoppeln aus: leere Auswahl/fehlende Bestätigung, veraltete Revision, erfolgreiche selektive Anlage mit Audit-Aufruf und Wiederholungsschutz. Ausgang: 3 Errors von 7 Tests; Kandidat: 7/7 OK; py_compile beider Dateien erfolgreich. Lokale Ausgangsblobs entsprachen dem Remote-Stand; lokal geprüfte Kandidatenblobs: 136755ba686c70771b2f821ddff87b7add6aee86 und 8b3c02377ce2d66f7d02a573f4b75198c74be0bd. Native CI des Kandidaten, echte GUI und Enterprise-Abnahme stehen noch aus; die Testdoppel beweisen keine ORM-Persistenz.

## Grenzen / Übergabe
GitHub-API verfügbar. Git ls-remote scheitert an DNS. Chromium 144 tatsächlich gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID, Installations-/Serverlogs; keine Combined-Status-Einträge des Ausgangs-SHA. Kein lokales Odoo/PostgreSQL. Offener PR #1 verweist auf den Ausgangsbranch und wird nicht gemergt. Isolierter SHA-basierter Arbeitsstand, keine Produktiv- oder historische Datenänderung. Keine neue Automation.
Nächster Schritt: erneute native Regression und GUI prüfen; strukturelle operative Mehrfachallokation (Bestellerzeugung, Bedarf, Lager/Retouren und Rechnungszuordnung) bleibt offen. Keine vollständige Abnahme.
