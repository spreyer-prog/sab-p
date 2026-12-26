# Positionszuordnung – 19.0.5.144.0

Ausgangscommit: `32adf9875ed686c676acd1fd6aad69b9d05577d2`. Beide GitHub-Push-Workflows des Ausgangscommits melden success; kein SHA-bezogener Odoo.sh-Nachweis verfügbar.

## Umfang

- Native `purchase.order.line.create/write` prüfen explizite Zuordnung und effektive Defaults vor dem eigentlichen Schreibpfad.
- Keine SAB-P-Position (auch manuell ergänzte ohne Bedarfslink) in eine unmarkierte Bestellung verschieben. Ein expliziter Bedarfslink auf unmarkierte Bestellungen wird abgewiesen.
- Bestehende geordnete Mitgliedschaftssperren werden wiederverwendet; kein neuer Tabellenbestand, keine Migration oder rückwirkende Änderung bestehender Belege.
- SAB-P-zu-SAB-P und normal-zu-normal bleiben im Rahmen der vorhandenen Rechte und Prüfungen möglich. Keine zweite Technikfreigabe. Unverwandte Positionsänderungen bleiben unberührt.
- Die Regel schützt den expliziten Zuordnungspfad, nicht sämtliche indirekten oder eigenständigen Verknüpfungsmanipulationen. Löschen und bewusstes Neuanlegen unabhängiger Standardbestellungen ist nicht Gegenstand dieses Pakets.

## Nachweis

Sechs isolierte Tests mit den tatsächlichen create/write-Methoden und Recordset-Doubles lokal bestanden; Python-Syntax der beiden neuen Dateien und der ergänzten Odoo-Testmethoden lokal geprüft. Zwei Odoo-TransactionCase-Tests ergänzt, lokal nicht ausgeführt. Die Testumgebung besitzt weder Odoo noch PostgreSQL/Docker.

## Offene Abnahme

- Echte Odoo.sh-Integration/Upgrade, Sperrkonkurrenz, ACLs und indirekte X2many-/Import-Pfade.
- Bedarfslink-Integrität in beiden Richtungen (direkte Änderung, Löschung, Kopie) gesondert untersuchen; keine historischen Links automatisch reparieren.
- RFQ-/Mailversand und Versand über alternative Standardpfade absichern.
- Beim bestehenden Lieferanten-Merge ist der sent-Pfad mit cancel/draft angesichts des neuen Statusschutzes separat zu prüfen; keine Änderung an Storno- oder historischen Bestellpfaden in diesem Paket.
