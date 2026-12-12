# Gemeinsame Lagerplanungs-Transaktionssperre – 19.0.5.171.0

Stand 10.12.2026. Ausgangs-HEAD 1017020c1abee2d5c682fa1b806494a289024540.
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48416725384) und
[Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48416725374)
der Version 170.0 erfolgreich. Kein Odoo.sh-Commitstatus.

Die private Sperrtabelle hält genau eine Zeile pro Firma und Produktvariante,
bewusst lager- und einheitenübergreifend. Alle Schlüssel eines Batches
(einschließlich alter und neuer Zuordnungen) sind vollständig vor SQL zu
validieren, zu deduplizieren und in identischer Reihenfolge zu erwerben.
Jeder Erwerb erzeugt per UPSERT eine neue Zeilenversion. Eine reine
Zeilensperre ohne Änderung aktualisiert unter REPEATABLE READ keinen alten
Transaktionssnapshot. Serialisierungs-/Deadlockfehler dürfen nicht in
scheinbare Erfolgsmeldungen umgewandelt werden; die gesamte Transaktion
muss an der vorgesehenen Retry-Grenze neu begonnen werden.

Die Sperre ist noch nicht operativ verbunden. Keine Änderung von
Angebotswerten, Freigaben, Bestellungen, Lagerbuchungen oder Historie.
Keine öffentliche ACL; private SQL-Funktion ohne RPC-Exposition.
Vor operativer Anbindung: serverseitig autorisierte vollständige Schlüssel,
gemeinsame Sperrreihenfolge mit Materialänderung, Lagerrevision, Bestellungen
und nativen Odoo-Schreibwegen sicherstellen; Bestands-/Historienvollständigkeit
und tatsächliche Paralleltransaktionen prüfen. Unbeteiligte native Odoo-
Schreiber werden durch diese Tabelle noch nicht serialisiert. Sperrwartezeit,
Deadlocks, Erstinsert, Rollback und Retry mit zwei unabhängigen PostgreSQL-
Transaktionen nachweisen; eine Sperre allein verhindert keine Überbestellung.

Lokale Syntaxprüfung der vier neuen Python-Dateien und fünf isolierte
SQL-Vertragstests mit Cursor-Double erfolgreich. Ein echter Odoo-Test für
Tabellen-UPSERT und privaten Manipulationsschutz ist in der Community-CI
registriert; noch nicht lokal ausgeführt. Lokale Odoo-/PostgreSQL-Umgebung
und direkter authentifizierter Odoo.sh-Zugang fehlen. Keine Abnahmebehauptung.
