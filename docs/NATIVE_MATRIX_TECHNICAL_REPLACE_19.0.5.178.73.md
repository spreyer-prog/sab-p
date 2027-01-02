# 19.0.5.178.73 – Technischer Sammelaustausch aus der Materialmatrix

Datum 13.12.2026. Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand.
Ausgang 2fe02b051c6fc134ea5a80332415cb73694b2f9f, Modul 19.0.5.178.72, beide GitHub-Actions erfolgreich
(49118096981 / 49118096926). Gelesene Jobs 151092917128, 151092917357,
151092917230: 970/973 isolierte Python-Prüfungen (3 übersprungen),
75 isolierte JS-Prüfungen, 344 native Odoo-Tests ohne Fehler,
fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben. Separate native
Aggregationsdiagnose: 7 statt 3 echte Bestellzeilen, weiterhin offen.
Die vorherige native Matrix-Regression ist damit auf 178.72 bestanden.

## Funktion
Auftrag -> Gesamtmaterialmatrix -> Technik: alle bearbeitbaren Zuordnungen
dieses Artikels -> Zeilen auswählen -> Ausgewählte Artikel austauschen.
Ein nativer Dialog zeigt die betroffenen Schränke und alten Mengen/EK.
Der Benutzer wählt einen anderen vorhandenen Materialartikel, kontrolliert
den aus dem Firmen-Standardpreis vorgeschlagenen EK und begründet die Änderung.
Kein stillschweigender Übertrag des alten Lieferantenartikels/Preises.
Das Speichern verwendet die bestehenden technischen CRUD-/Auditpfade;
unveränderte Mengen, Einheiten, Quellen und eingefrorene Angebotsbasis.
Keine neue Materialdatenbank und keine Buchungs-/Bestellhistorienänderung.

Konservative Begrenzung: nur aktuelle Zuordnungen desselben Artikels in
technisch bearbeitbaren Schränken eines Auftrags; exakt gleiche native UoM,
positiver geprüfter Netto-EK, kein Montagezeit-/Dienstleistungsartikel.
Unbewertete und abweichende Einheiten sind im Sammeldialog gesperrt.
Technik-/Admin-Rollen, normale ACL, Bomsperren und serverseitiger
Ausgangssnapshot; veraltete Auswahl und Wiederholung nach Änderung abgewiesen.
Kein sudo für Materialänderung; bestehende Auditlogik protokolliert je Schrank.

## Nachweise / Grenzen
Lokale Syntaxprüfung des neuen Methodenkörpers und fünf isolierte
Regressionsprüfungen mit Ersatzobjekten erfolgreich (keine Odoo-Laufzeit).
Native Regression hinzugefügt: UV1/UV3 ersetzen, UV2 unverändert,
Lieferant gelöscht, EK neu 17 statt 10, Angebot unverändert,
pro Schrank eine Revision, Projekt-EK 264 statt 180, veraltete Auswahl,
fehlender EK, Wiederholung, fehlende Rolle und Freigabe prüfen.
Neue native CI und wirkliche GUI-Auswahl/Onchange/Reload noch nicht abgenommen.
Chromium/Playwright startete, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR;
kein authentifizierter Build-/Logzugriff. Direktes Git DNS fehlgeschlagen,
GitHub-Connector verfügbar. Kein Zugriff auf Produktionsdaten.
Bestellaggregation, Einkaufs-Sammelaustausch und vollständige
revisionsübergreifende Abrechnung bleiben offen.
