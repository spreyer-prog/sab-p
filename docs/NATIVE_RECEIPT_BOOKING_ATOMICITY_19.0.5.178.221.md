# Atomare native Wareneingangs-/Retourengrenzen – 20.12.2026

Ausgang: `5cd5f8eed7f9217df694cbbbfc1dfb6366330dab`, Modul 19.0.5.178.220. Ziel: 19.0.5.178.221, ausschließlich agent/leitfaden-gesamtstand.

## Befund und Umsetzung

Die bisherige operative Rechnungssperre umschließt beide nativen Buchungseinstiege, setzt aber keinen eigenen Savepoint für die gesamte Lagerbuchung. Auch der Retourenwizard erzeugt den nativen Entwurf vor der nachgelagerten Herkunftsprüfung. Fängt ein serverseitiger Aufrufer einen späteren Fehler ab, kann ohne eigene Transaktionsgrenze bereits geänderte Zuordnung bzw. bereits erstellte Bewegung bestehen bleiben. Ein regulärer RPC-Rollback ist nicht dasselbe wie diese Garantie.

Die vorhandene native Buchungsgrenze umfasst nun einen Savepoint für geschützte SAB-P-Lieferantenbewegungen (Wareneingänge, Retouren und Ersatzlieferungen), sowohl bei button_validate als auch bei _action_done. Der bestehende aufruflokale Rechnungs-/Gutschriftenschutz bleibt aktiv. Normale, nicht geschützte Transfers erhalten keinen zusätzlichen Savepoint. Der native Retourenwizard umfasst Erzeugung und nachfolgende Zuordnungsprüfungen in einem Savepoint. Keine zusätzliche Buchungslogik, keine neue Rechtefreigabe, keine historischen Korrekturen.

## Prüfungen

- Tatsächlich gelesene Ausgangs-CI: Schnelltests 50594151843 success, Job 156114331579: 1866 Python-Tests OK; JS Job 156114331776: 8/8 und 13/13. Community 50594151819 success, Job 156114331047: 430 reguläre native Tests ohne Fehler, 8 PostgreSQL-Tests, vier reale ORM-Parallelszenarien, beide Mindestbestandsproben PASS, Matrix-GUI einschließlich dauerhafter Lieferantenzuordnung, direkter Mengenänderung, Austausch und Entfernung PASS.
- Die beiden separaten Aggregationsproben im selben gelesenen Log scheitern ausdrücklich: 7 statt 3 und 2 statt 1. Keine Aggregation oder Gesamtfreigabe.
- Zwei vollständige, SHA-identische Ausgangsmodelle isoliert übernommen. Neue Regression führt die tatsächlichen Klassenmethoden mit synthetischen Transaktionsdoppeln aus. Ausgang: fünf Testmethoden, sechs fehlgeschlagene Assertions/Subtests. Kandidat: 5/5 erfolgreich; beide Modelle und neue Testdatei syntaktisch kompiliert. Keine lokale Odoo- oder PostgreSQL-Laufzeit.
- Vorhandene isolierte Testdoppel an die Cursor-Savepoints angepasst. Native Retourenregression erweitert: Fehler im Wizard, verweigerte Rolle, automatische Gutschrift und absichtlich erst nach dem Ledgerfehler abbrechende native Buchung ohne einen den Fehler maskierenden externen Test-Savepoint. Diese native Regression ist noch nicht auf dem Kandidaten ausgeführt; neue CI separat prüfen.

## Grenzen

Direktes Git scheitert an DNS. Chromium tatsächlich gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, kein authentifizierter Zugriff auf Build/Logs oder Entwicklungs-URL. GitHub-API verfügbar, keine Odoo.sh-Statuseinträge am Ausgangscommit. Kein Produktivzugriff. Keine Migration und keine Änderung bestehender Bestell- oder Lagerhistorie. Die operative Mehrfachallokation und verbindliche revisionsübergreifende Nachtragsabrechnung bleiben offen.
