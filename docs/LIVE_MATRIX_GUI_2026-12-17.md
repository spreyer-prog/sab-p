# Live-GUI-Abnahme der Materialmatrix – 17.12.2026

Ausgang: `ac43861d083804338ce239ac65ee0e677d964e05`, Modul 19.0.5.178.154. Keine Änderung der Modulversion oder der fachlichen Buchungslogik.

## Neuer verbindlicher Community-Test
Der vorhandene GitHub-Integrationsworkflow startet nach den bisherigen nativen Tests einen realen Odoo-19-Webserver auf der frischen synthetischen Datenbank `sab_ci`. Ein neuer, nicht administrativer Testbenutzer mit Projektleitungs- und Vertriebsrechten öffnet im Chromium-Browser den synthetischen Auftrag und den sichtbaren Button „Materialmatrix öffnen“. Die Matrix muss UV1, UV2, UV3 mit jeweils 6 Stück anzeigen. Der Klick auf UV3 öffnet den tatsächlichen technischen Editor. Die Änderung auf 9 Stück erfolgt über die UI, nicht über einen RPC-Schreibaufruf. Nach Speichern muss die Matrix ohne manuelles Neuladen 6/6/9 zeigen. Lesender ORM-Abgleich kontrolliert die drei Originalpositionen, 180 EUR unveränderte Angebots-EK, 210 EUR aktuelle EK und genau eine zusätzliche technische Revision in UV3. Screenshot und Testprotokoll werden als CI-Artefakt gespeichert. Fehler führen zu einem roten Lauf, nicht zu einem angenommenen Erfolg.

Der bestehende interne Docker-Verbund und die Cleanup-Funktion bleiben erhalten. Ausschließlich ein dynamischer Loopback-Port wird veröffentlicht. Die Testdatenanlage verlangt eine explizite CI-Markierung und Datenbankname sab_ci; Browser akzeptiert ausschließlich HTTP auf 127.0.0.1 mit Port. Flüchtiges Testpasswort wird im Runner erzeugt und nicht in Artefakte geschrieben. Keine produktiven Daten, kein Zugriff auf Odoo.sh.

## Nachweisgrenze
Ausgangscommit: Schnelltests 49955291072 (1471 Python-Tests erfolgreich, JavaScript erfolgreich); Community 49955291056 (393 native Tests, 5 PostgreSQL-Prüfungen, 2 Mindestbestandsprüfungen erfolgreich). Separate Bestellaggregationsproben weiterhin 7 statt 3 und 2 statt 1.

Lokal: Python-Syntax des neuen Browserprogramms und acht Schutz-/URL-Prüffälle erfolgreich. Chromium verfügbar; keine lokale Odoo-/PostgreSQL-Runtime und kein Docker. Odoo.sh-Anmeldung weiterhin nicht möglich (ERR_BLOCKED_BY_ADMINISTRATOR). Neue Live-GUI-Prüfung muss erst auf dem neuen Commit in CI ausgeführt und anhand des PASS-Markers geprüft werden. Keine vollständige Abnahme, kein Odoo.sh-Nachweis. Dieser Test prüft zunächst den technischen Mengenänderungspfad, nicht die gesamte Matrix, NTG oder Bestellaggregation.

Nächster fachlicher Schwerpunkt bleibt die konsistente Mehrfachallokation der Bestellungen mit Lager-, Retouren- und Rechnungszuordnung. Ergänzende GUI-Fälle erst nach dem tatsächlichen Ergebnis dieses Gates.
