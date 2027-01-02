# Wareneingang: serverseitig unveränderlicher Prüfstand – 19.0.5.178.243

Ausgang `65ee5fa3fa1ff0c52b9e239d966ad73ecbb90ac6`, ausschließlich `agent/leitfaden-gesamtstand`.
Ausgangs-CI 50795519455 und 50795519440 completed/success; tatsächliche Logs
2013 Python, 444 reguläre native Tests, 8 PostgreSQL-Tests, 4 reale parallele ORM-Szenarien,
2 Mindestbestandsproben. Separate Aggregationsdiagnosen weiterhin 7 statt 3,
projektübergreifend 2 statt 1 und Mischbestellung 2 statt 1. KNOWN_FAIL ist keine Abnahme.

Operativer Befund: Der Konditionen-/Material-Snapshot der Version .242 war ein
readonly-Feld in der Ansicht, aber im Transientmodell über create/write weiterhin
änderbar. Ein RPC-/ORM-Aufruf konnte den Prüfstand eines offenen Dialogs durch
einen neueren ersetzen; auch Gruppenzugehörigkeit und Bestell-/Pickingbezug
waren nicht serverseitig unveränderlich. Die bestehende Sperre veralteter
Dialoge war damit keine verlässliche Grenze.

Der private, aus der aktuellen nativen Bestellung rekonstruierte Dialogaufbau
ist nun der einzige Erzeugungspfad für Dialog und Zeilen. Die Berechtigung gilt
nur im laufenden Server-Aufruf mit identischem Cursor und Benutzer, nicht über
RPC-Kontext. Schreibbar bleiben Lieferscheindaten, Liefermenge, ausdrückliche
Übermengenbestätigung sowie reversible Rückstellung; bei One2many-Schreibvorgängen
nur Updates bereits zugehöriger Zeilen. Fremde, neu angelegte oder umgehängte
Zeilen, geänderte Snapshot-/Gruppen-/Zuordnungsfelder und erneute direkte
Dialogerzeugung sind gesperrt. Die unveränderte native Buchungsprüfung prüft
weiterhin alle tatsächlichen Mengen und Identitäten. Keine Änderung an
historischen Bewegungen, Bestellungen oder Rechnungen.

Lokal 10 isolierte Tests des neuen Guards bestanden; native Regression im
bestehenden synthetischen Teil-/Restzugang ergänzt (veralteten Prüfstand nicht
ersetzbar, Direktanlage gesperrt, native Inline-Bearbeitung/Rückstellung/
Wiederherstellung weiterhin möglich). Kandidaten-CI und GUI-Abnahme gesondert offen.

Chromium 144 tatsächlich gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR;
direkter Git- und Odoo.sh-DNS fehlgeschlagen. Kein lokales Odoo/PostgreSQL.
GitHub-API verfügbar; offene PR zur Branch-Rebase-Integration vorhanden, keine
Änderung daran. Externe Arbeitsstände nicht vollständig einsehbar.
Erwarteter Remote-HEAD muss vor Aktualisierung exakt übereinstimmen.
Keine zusätzliche Automation. Keine Mehrfachallokation in diesem Paket.
