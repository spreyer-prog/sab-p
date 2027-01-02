# Serverseitiger Angebotskopf und Freigabenachweis – 19.0.5.178.199

Ausgang: `79b72c95dc481a1e053acf7686b298dbe67b71aa`, Modul 19.0.5.178.198. Ausschließlich agent/leitfaden-gesamtstand.

## Befund am tatsächlichen Ausgangscode

In sale_order.py übersprang der über RPC übermittelbare Kontextwert sab_offer_release_write die bestehende Kopfsperre. Außerdem war der Freigabestatus einschließlich Zeit und Benutzer nicht in dieser Sperre enthalten. Damit konnte ein direkter Schreibaufruf den Freigabenachweis zurücksetzen oder ohne die Freigabeaktion setzen. Diese Korrektur betrifft neue Schreibvorgänge; keine historische Vertrags-, Angebots- oder Buchungsänderung.

## Operative Korrektur

- Neue Angebote beginnen ausschließlich mit serverseitig kontrolliertem Entwurfsstatus und leeren Freigabedaten. Explizite und Kontextvorgaben für fremde Freigabedaten werden abgewiesen; Benutzerdefaults können sie nicht einschleusen.
- Der vorhandene Freigabebutton behält seine fachlichen Prüfungen. Die anschließende private Speicherung gestattet genau die drei Freigabefelder für denselben Cursor, Benutzer und Datensatz; der Scope endet auch bei einer Exception. Direkte Schreibvorgänge, auch mit dem alten Kontextflag, können weder einen Entwurf freigeben noch eine Freigabe zurücksetzen.
- Die kaufmännischen Kopffelder sind unabhängig von dem alten Kontextflag gesperrt. Firma, Währung, Preisliste, Steuerposition und native Vertragsnotiz sind ergänzt. Die Prüfung läuft auch vor der vorgelagerten Projektpreisbindung. Native Statusübergänge und Kundenbestellreferenz sind keine Freigabemetadaten. Eine Revision bleibt ein bearbeitbarer Entwurf.
- Zwei synthetische native Abrechnungsfixtures mit rein nativen Auftragspositionen verwenden nun die private Persistenzfunktion, nicht den frei übergebbaren Kontext. Der native Vertriebsbenutzer prüft zusätzlich die Kopfsperre. Normale Freigabe, unveränderlicher Originalpreis, erneutes Freigabebetätigen und Revision sind in der Workspace-Regression ergänzt.

## Nachweise und Grenzen

Ausgangs-CI [Schnelltests 50456657400](https://github.com/spreyer-prog/sab-p/actions/runs/50456657400) success: Job 155686624503, 1697 isolierte Python-Prüfungen; JavaScript-Job success (isolierte Frontendprüfungen). [Community 50456657395](https://github.com/spreyer-prog/sab-p/actions/runs/50456657395) success: Job 155686624258, 0 failed/0 errors of 420, 8 PostgreSQL-Tests, vier reale ORM-Parallelszenarien, beide Mindestbestandstests PASS; echte Community-Matrix-GUI inklusive Ersatz, Entfernung, Technikfreigabe, Einkauf und Lieferantenspeicherung PASS. Der Fehler bei der ungebuchten Abschlagsbereinigung der Version .197 tritt im regulären .198-Lauf nicht mehr auf.

Beide separaten nativen Aggregationsdiagnosen bleiben KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Grüne CI ist damit keine vollständige Abnahme.

Kandidatenprüfung lokal: 11 isolierte Python-Tests an den rekonstruierten tatsächlichen Kandidatenmethoden mit ORM-Doppeln erfolgreich, Syntax der lokalen Ausschnitte geprüft. Die vollständige neue CI sowie die neuen nativen Rollen-/Freigabetests sind erst nach Veröffentlichung nachweisbar. Kein vollständiger lokaler Checkout, kein lokales Odoo/PostgreSQL. Chromium 144 gestartet, Aufruf des vorgegebenen Entwicklungsbranches ERR_BLOCKED_BY_ADMINISTRATOR, direkte Git-/Odoo.sh-DNS-Auflösung fehlgeschlagen. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log verfügbar. Offener PR #1 unangetastet.

Die Korrektur schließt den Angebotskopf ab, nicht sämtliche Kalkulationsmodell-Kontextpfade. Keine Aktivierung der revisionsübergreifenden Abrechnung oder operative Projektaggregation. Nächster wesentlicher Entwicklungsschritt bleibt die gemeinsame native Mehrfachallokation einschließlich Wareneingang, Retouren und Projektmengen. Keine Produktivfreigabe.
