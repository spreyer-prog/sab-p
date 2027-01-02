# Materialmatrix: direkte Übergabe und Einkaufs-GUI (19.0.5.178.159)

Stand 17.12.2026. Ausgangscommit 5abf593d27312fe813a0f9e004a4cc7fd7b0a179, ausschließlich agent/leitfaden-gesamtstand.

## Nachgewiesener Ausgangsstand
- GitHub Schnelltests: https://github.com/spreyer-prog/sab-p/actions/runs/50005234313 erfolgreich (1500 ausgeführte Python-Testfälle laut Log, JavaScript-Job erfolgreich).
- Community: https://github.com/spreyer-prog/sab-p/actions/runs/50005234304 erfolgreich; 396 native Odoo-Tests ohne Fehler, 5 PostgreSQL-Prüfungen, beide Mindestbestandsproben PASS.
- Reale Community-Browserprüfung: UV1=6, UV2=6, UV3=9, Angebotsbasis 180 EUR, aktuell 210 EUR; UV3 technisch freigegeben mit eingefrorenem EK 90 EUR; UV1/UV2 bleiben Entwürfe. Audit-Revision erhöht. Kein Enterprise-Nachweis.
- Die zwei separaten Aggregationsproben melden weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Grün bedeutet hier ausdrücklich keine vollständige Abnahme.

## Funktionspaket
Nach technischer Freigabe erscheint im Kostenbereich der Auftragsmatrix der direkte Link „UV… – Für Einkauf zusammenfassen“ für einen noch nicht übergebenen Verteiler. Er öffnet den vorhandenen Beschaffungspaketassistenten mit vorausgewähltem, explizitem Verteiler; die Anlage erfolgt erst nach Bestätigung. Bestehende Rollen-, Zuordnungs-, Transaktions- und Doppelübergabeprüfungen bleiben maßgeblich. Keine neue pauschale technische Freigabe und keine automatische Bestellfreigabe. Bereits übergebene Verteiler werden nicht erneut angeboten. Technische und Angebotskosten bleiben unverändert.

Der native Regressionstest prüft die tatsächliche Anlage eines Pakets für UV3, falsche bzw. fremde IDs, unberechtigte und nicht freigegebene Verteiler sowie die Ablehnung einer erneuten Übergabe. Der Community-Browsertest ist um die echte Übergabe und einen separaten Einkaufstest ohne Projektleiter-, Administrator-, Vertriebsleiter- oder Bestellfreigaberolle erweitert. Er prüft die direkte Öffnung des Lieferantendialogs aus der Paketmatrix (ohne Lieferantenanlage) und die Mengenänderung 9 auf 10 mit Angebots-EK 60, Technik-EK 90, aktuellem EK 100 und beiden Abweichungen. Die Prüfung kontrolliert die Original- und Paketzeilen sowie die unveränderten Freigabestände. Neue PASS-Marker sind für den Community-Workflow verpflichtend.

## Prüfung und Grenzen
Lokal: 6 isolierte JavaScript-Prüfungen auf Kandidaten-Widget und 4 isolierte Python-Prüfungen der Kandidaten-Renderfunktion erfolgreich; Syntax der geprüften Dateien erfolgreich. Die neuen nativen und GUI-Prüfungen müssen am neuen Commit ausgeführt werden. Kein lokaler vollständiger Odoo-Checkout oder native Laufzeit. Chromium tatsächlich gesteuert; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, kein authentifizierter Zugriff auf Build, Installations- oder Serverprotokolle. GitHub-API verfügbar, direkter Git-Checkout wegen DNS nicht möglich. Isolierter Git-Baum, keine Produktiv- oder historischen Datenänderungen.

## Offene Arbeit
Die native Bestellaggregation bleibt unvollständig. Das derzeitige singuläre Bedarfsmodell darf nicht durch blindes Zusammenführen von Bestellzeilen beschädigt werden. Nächster operativer Schwerpunkt: persistente mengenbezogene Mehrfachallokation einschließlich Wareneingang, Rückgabe und Rechnungsabgleich. Auch die revisionsübergreifende Nachtragsabrechnung und Enterprise-Gesamtabnahme bleiben offen.
