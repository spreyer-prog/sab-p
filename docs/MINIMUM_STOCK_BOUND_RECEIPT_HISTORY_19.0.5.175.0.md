# Historische native Bestellposition – 19.0.5.175.0

Stand 10.12.2026. Ausgangs-HEAD `36bd3b1764903b84b70206bacebdb1456112d842`.
Beide GitHub-Workflows des Ausgangsstands erfolgreich:
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48461191056),
[Community](https://github.com/spreyer-prog/sab-p/actions/runs/48461190972).
Keine Odoo.sh-Statusmeldung zum Ausgangs-SHA.

Private, noch nicht operativ aufgerufene Rechenfunktion
`reconcile_bound_receipts`: abgeschlossene direkte Eingänge und physische
Lieferantenrückgaben (mit geprüfter ursprünglicher Eingangsidentität) werden
mit dem gemeldeten Nettozugang abgeglichen. Nur tatsächlich offene native
Eingangsbewegungen zählen als künftiger Zugang. Stornierte Rückstände und
Retouren ohne Ersatzauftrag erzeugen keine fiktiven Zugänge. Unter- und
Überdeckung der **Bestellposition**, nicht des Materialbedarfs, bleiben getrennt.
Ein abgeschlossener Wareneingang darf nicht nochmals als Zukunftszugang
angerechnet werden. Auch darf er nicht pauschal vom Materialbedarf abgezogen
werden: erst tatsächlich kommissionierte Mengen reduzieren diesen Bedarf.

Beispiele bei Bestellung 10: Teilzugang 4 und offener Rückstand 6 → Zugang 6;
stornierter Rückstand → Zugang 0, Bestellunterdeckung 6. Vollzugang 10,
Rückgabe 3 ohne Ersatz → Nettozugang 7, offener Zugang 0; nur bei tatsächlichem
offenen Ersatz 3 wird dieser berücksichtigt. Überlieferung wird separat
ausgewiesen. Keine automatische neue Bestellung oder Nachbuchung.

Zehn isolierte Regressionstests und Python-Syntax lokal geprüft. Keine
Odoo-Laufzeit lokal. Der künftige private ORM-Adapter muss auch vollständig
sichtbare Rückgaben ohne direkte Bestellzeilenbindung, Zustände, tatsächliche
Mengeneinheiten, Lagerwege und Bewegungsidentitäten prüfen. Rückgaben ohne
kaufmännische Anpassung von qty_received, Retourenketten und Mehrstufenwege
werden nicht geraten; bei Abweichung ist die Diagnose gesperrt.

Aus Quellcodeprüfung: `sab_odoo_stock_bridge.py` spiegelt Zugänge und
Kommissionierungen, reserviert anschließend im SAB-Ledger und verwendet bei
der Spiegelung teilweise die Bestell-UoM. Deshalb darf weder ein Ledger-Issue
blind als Kommissionierung noch ein gleichlautender Legacy-Reservierungswert
blind als native Reservierung gelten. Die Produkt-/Lager-/Einheitenbeweise,
Spiegelabgleich (insbesondere commission_issue/commission_release), offene
Reservierungen und bereits vollständig gelieferte, aber nicht kommissionierte
Bedarfe müssen separat in die gemeinsame Lesekette eingebunden werden.
Keine Veränderung vorhandener Buchungen, kein neuer operativer Aufruf,
kein Produktivzugriff, kein Merge.
