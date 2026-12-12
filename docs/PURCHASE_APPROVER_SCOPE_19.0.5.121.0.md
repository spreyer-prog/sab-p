# Bestellfreigabe: serverinterne Änderungssperre – 19.0.5.121.0

Stand 07.12.2026. Ausgangs-HEAD: fe43a294b604225cb83f7785ac4815598e63d26f. Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand. Dieses abgegrenzte Paket härtet die bereits vorhandene allgemeine Bestellfreigabe als Voraussetzung der Artikelampel. Es implementiert noch keine persistenten Gelb-/Rot-Anträge und verändert weder die Material-/Technikfreigabe noch Bestellmengen, Lagerbuchungen, Angebotswerte oder bestehende Historie.

## Befund und Korrektur

Der bisherige Header-Schreibschutz akzeptiert den vom Aufrufer setzbaren Kontextwert sab_purchase_approval_transition. Im isolierten Test der tatsächlichen Guard-Methoden lässt sich die Sperre so umgehen. Ob weitere ORM-Schichten einen solchen Aufruf in einer realen Datenbank abweisen, ist noch nicht nachgewiesen.

- Nur der serverseitige Aufruf button_approve öffnet kurzzeitig einen internen Schreibbereich für den tatsächlichen Benutzer, Datenbankcursor und die ausdrücklich ausgewählten Bestellungen. Vorher normale Schreibrechte prüfen; keine Rechteerhöhung. finally stellt den vorherigen Bereich auch bei Ausnahme wieder her. Ein RPC-Kontextwert berechtigt nicht mehr.
- Reine Bestellfreigeber dürfen die SAB-P-Kennzeichnung nicht setzen oder entfernen, geschützte Bestellungen auch nicht löschen.
- Kontextvorgaben beim Erstellen einer Bestellung bzw. Bestellposition werden ebenso berücksichtigt wie explizite Feldwerte. Das Verschieben einer Position prüft Quell- und Zielbestellung.
- Keine Änderung am operativen Einkauf oder an normalen Odoo-Bestellungen beabsichtigt; der isolierte Test bestätigt die Delegation im Modell-Stub, nicht die tatsächlichen Odoo-ACLs.

## Prüfung und Abnahme

Lokaler isolierter Test: 11 Testmethoden bestanden. Identische Tests gegen den zuvor per GitHub-Blob-SHA verifizierten Originalcode: 9 fehlgeschlagene Assertions einschließlich Untertests. Python-Kompilierung der drei geänderten/neu angelegten Python-Dateien erfolgreich. Diese Tests führen die echten Guard-Methoden mit Recordset-Doubles aus, nicht die Odoo-Registry oder PostgreSQL.

Drei zusätzliche Odoo-TransactionCase-Methoden sind in test_standard_purchase_approver_edit_security.py vorbereitet. Sie prüfen manipulierten Kontext vor und nach einer echten Bestellfreigabe, Erstellen/Löschen und das Verschieben/Erstellen von Bestellpositionen. Die ursprüngliche Freigabeprüfung bleibt erhalten. Diese Datenbanktests wurden hier nicht ausgeführt. GitHub Actions sowie Odoo.sh sind getrennt am veröffentlichten Commit zu prüfen.

## Weiterer konkreter Quellcodebefund

sab_supplier_confirmation.py schreibt bei der Freigabe von bedarfsbezogenen Bestellungen zusätzliche Bestellpositions-Snapshots *nach* super().button_approve(). Der bestehende Positions-Guard lässt einen reinen Freigeber nicht schreiben; die bisherige Testmethode verwendet nur eine manuelle Serviceposition ohne Bedarfsverknüpfung. Deshalb besteht ein begründetes Risiko, dass echte verknüpfte Bestellungen beim Freigeben durch einen reinen Freigeber scheitern. Auch die gesonderte Übernahme einer Lieferanten-AB-Abweichung ruft Schreibmethoden auf. Diese Pfade sind vor Änderungen an Bestellhistorie in einer isolierten Odoo-Datenbank mit dem tatsächlichen Freigeber zu reproduzieren. Dieses Paket erweitert dafür bewusst keine Schreibrechte und ändert den AB-Ablauf nicht.

Nächster Schritt: tatsächliche Odoo-Integration des Freigeberwegs einschließlich Snapshot, anschließend persistente Artikel-Ampelfreigaben und verbindliche serverseitige Prüfungen bei Bestätigung, Versand und Sammelbestellung. Keine zweite Technikfreigabe. Die Mindestbestandskorrektur bleibt ein separates Paket.
