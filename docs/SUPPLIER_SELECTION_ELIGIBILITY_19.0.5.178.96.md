# 19.0.5.178.96 – Lieferantenauswahl statt Sackgasse

Ausgang: 573ee40ac7b7086bc816f73d9905b4af4fcfe3cd, 14.12.2026. Nur agent/leitfaden-gesamtstand.
Die beiden Ausgangs-CI-Läufe 49291915251 und 49291915030 sind success.
Gelesenes Community-Log 151661305425: 361 native Tests ohne Fehler, beide Mindestbestandsproben PASS, separate native Projektaggregation weiterhin 7 statt 3 (ein fehlgeschlagener Test). Keine Gesamtfreigabe.

## Operativer Fehler und Korrektur

Die native Bestellaktion und der Kostenauswahldialog hatten eine schwächere Lieferantenkandidatenprüfung als die fehlende-Lieferanten-Zuordnung. Ein aktiver Artikel eines archivierten Lieferanten bzw. eines archivierten oder fremden Kontakts konnte dadurch die Zuordnungsmaske verhindern. Die Zuordnung selbst wies denselben Kandidaten ab. Leere Lieferantenartikelnummern oder unpassende Referenzeinheiten wurden erst später abgewiesen.

Alle drei Wege benutzen jetzt dieselbe bestehende Suchmethode der Zuordnung, einschließlich Referenzeinheit des Bedarfs und nichtleerer Lieferantenartikelnummer. Auch der bestehende kontrollierte Materialkostenservice prüft beim Anwenden erneut die Kandidaten. Der direkte Zuordnungs- und Kostenprüfungsweg bleibt erhalten. Keine automatische Änderung alter Stammdaten, kein Umgehen der Freigabe, keine Änderung von Angebotsbasis, Technikbaseline oder historischen Bestellungen. Kein neues Berechtigungsmodell. Die native direkte Bestell-API außerhalb der Auswahl bleibt unverändert.

## Tests und Grenzen

Acht lokale isolierte Methodenkörperprüfungen mit Doppeln erfolgreich. Ausgangsmethode: zwei Fehlassertionen, ein Fehler wegen bisher fehlendem Parameter. Zwei native Regressionen ergänzt: ausschließlich archivierter Lieferant führt in Zuordnung und danach Kostenprüfung/Bestellung; archivierter Lieferant darf weder vorgewählt noch aus offenem Kostendialog angewendet werden. Kandidaten-CI muss gesondert geprüft werden. Keine lokale Odoo-Runtime oder vollständiger lokaler Checkout; SHA-basierte atomare Bearbeitung. DNS für Odoo.sh/GitHub direkt nicht verfügbar; keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Logs. GitHub-API verfügbar. Keine historische oder produktive Datenmutation. Projektaggregation und revisionsübergreifende Fakturierung bleiben offen.
