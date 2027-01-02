# Einkaufsampel und Testadministrator – 07.12.2026

**Fachlicher Auftrag:** Die Einkaufsampel ist eine beim Bestellen sichtbare, artikelbezogene Entscheidungshilfe. Die Testumgebung wird zunächst mit demselben SAB-P-Systemadministrator geprüft, der sowohl die Rolle „Geschäftsführung“ als auch „Einkaufsleitung“ besitzt. Die spätere Trennung realer Mitarbeiterrechte bleibt verbindlich.

## In Version 19.0.5.116.0 umgesetzt

- Die bereits definierten Gruppen `sab_project.group_sab_purchasing_manager` und `sab_project.group_sab_management` werden im Manifest **vor** dem SAB-P-Systemadministrator-Bootstrap geladen.
- Der Bootstrap gibt **ausschließlich vorhandenen Odoo-Systemadministratoren** auch diese zwei Rollen. Er macht nicht jeden Einkaufsmitarbeiter zum Geschäftsführer. Odoo-Systemadministratoren sind weiterhin explizit privilegiert; alle anderen Benutzer behalten die normalen Rechte.
- Die Artikel-Ampel (Grün/Gelb/Rot) wird direkt aus dem Odoo-Produktstamm in die SAB-P-Einkaufsbedarfsliste, das Bedarfsformular und die echte Odoo-Bestellposition eingeblendet. Für Gelb ist zusätzlich die artikelbezogene Höchstmenge einsehbar.
- Regressionstests prüfen die sichtbaren Ansichten, Modellverknüpfungen und die Bootstrapping-Reihenfolge.

## Noch nicht implementiert und deshalb nicht als erledigt behandeln

- **Gelb:** Bei Bestellmengen über der Höchstmenge einen Begründungs-/Freigabeantrag erzwingen; Entscheidung durch Einkaufsleitung oder Geschäftsführung, Ablehnung, Audit und Sperre.
- **Rot:** Für jede Menge Begründung und Freigabe ausschließlich durch Geschäftsführung; Einkaufsleitung benachrichtigen.
- Server-seitige Absicherung gegen direkte ORM-/Bestellaktionen, Änderungen nach Freigabe, Rücksetzung und Massenbestellungen.
- Odoo.sh-Integrationstests und praktischer Browserdurchlauf mit dem privilegierten Testadministrator sowie unabhängige negative Tests mit einfachen Mitarbeitern.

**Wichtig:** Die Ampelfarben in 19.0.5.116.0 sind eine sichtbare Vorstufe, noch keine wirksame Bestellsperre. Niemand darf die drei Farben als vollständig durchgesetzten Freigabeworkflow interpretieren. Die Produktivabnahme erfolgt erst nach gesondertem Odoo.sh-Test und vollständig implementierten Freigaberegeln.
