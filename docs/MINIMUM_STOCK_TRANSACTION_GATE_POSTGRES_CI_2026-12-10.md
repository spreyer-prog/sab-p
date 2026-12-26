# PostgreSQL-Parallelprüfung der Lagerplanungssperre – 10.12.2026

Ausgangs-HEAD: `323b32b67c364cdbc55027c61c5dcf6d419d46aa`, Modulversion 19.0.5.171.0.
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48426679522)
und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48426679666)
dieses Ausgangsstands sind erfolgreich abgeschlossen. Kein Odoo.sh-Commitstatus.

Das reine CI-/Abnahmepaket verändert keine Odoo-Modell-, View-, Berechtigungs-
oder Geschäftsdatenlogik. Die Modulversion bleibt deshalb unverändert.
Nach der frischen Community-Modulinstallation läuft eine zusätzliche
Python-Prüfung mit zwei voneinander unabhängigen PostgreSQL-Verbindungen
(REPEATABLE READ) gegen die tatsächliche installierte private Sperrtabelle.

Fünf Szenarien:
- Erstinsert nach einem bereits aufgenommenen alten Snapshot: SQLSTATE 40001,
  vollständiger Rollback und erfolgreicher erneuter Erwerb.
- Änderung einer bestehenden Sperrzeile: alter Snapshot muss ebenfalls
  SQLSTATE 40001 liefern; neuer Transaktionsstand kann fortfahren.
- Gehaltene Sperre blockiert dieselbe Firma/Produktvariante auch in anderem
  Lager (begrenzte Wartezeit, SQLSTATE 55P03); Rollback gibt die Sperre frei.
- Unterschiedliche Firma oder Produktvariante bleibt unabhängig disponierbar.
- Rollback einer Mehrschlüsseltransaktion hinterlässt keine Teilzuordnung.

Die Prüfung nutzt ausschließlich die frische CI-Datenbank sab_ci im internen
Docker-Netz, synthetische IDs, ein explizites CI-Opt-in und feste Testverbindung.
Sie wird vor der vorhandenen Containerbereinigung ausgeführt; ein Fehler
beendet den Job durch pipefail. Das Protokoll postgres-gate.log wird als Teil
des bestehenden Nachweisartefakts gespeichert. Keine historischen Daten,
keine Produktivverbindung, keine operative Aktivierung.

Lokal: Python-Syntax, Testentdeckung (fünf Methoden), Ablehnung der Ausführung
ohne CI-Opt-in, YAML- und Bash-Syntax geprüft. Fünf bestehende isolierte
SQL-Vertragstests erneut erfolgreich; Blob-Identität der geprüften Python-
und Workflow-Dateien bestätigt. PostgreSQL/psycopg2 und Odoo sind lokal nicht
verfügbar; die fünf neuen Datenbanktests sind noch nicht ausgeführt.
Der erste neue CI-Lauf muss separat verifiziert werden. Dies ist kein
Odoo.sh-Nachweis und kein Nachweis der operativen Vermeidung von Überbestellung.

Weiter offen: serverseitig autorisierte vollständige Alt-/Neuschlüssel,
gemeinsame Sperrreihenfolge und tatsächliche Teilnahme aller relevanten
SAB-P- und nativen Odoo-Schreibpfade, Deadlock-/Retry-Grenze im Odoo-Request,
Bedarfs-/Ledgerabgleich, reale Bestellerzeugung und Odoo.sh-Abnahme.
