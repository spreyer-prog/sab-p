# Native Zuordnung tatsächlich gezählter Lagerbewegungen – 19.0.5.178.178

Ausgang: 67c5dc9b6da68a3d723a5c7ac19fb380e7cfc723, ausschließlich agent/leitfaden-gesamtstand.

## Verifizierter Ausgangsstand

GitHub-Schnelltests 50243351237 und Odoo-19-Community 50243351270 completed/success. Gelesene Jobs 154960963851, 154960963582 und 154960963589: 1600 isolierte Python-Prüfungen insgesamt, JavaScript 8/8 und 9/9, 407 reguläre native Tests ohne Failures/Errors, fünf PostgreSQL-Paralleltests, zwei Mindestbestandsproben PASS, reale Community-Matrix-GUI inklusive Technikfreigabe, Einkaufsrolle und dauerhafter Lieferantenzuordnung PASS. Beide separaten Aggregationsproben weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Commitstatus-Liste leer. Die AB-Mengenänderungsregression aus .177 ist im nativen Job erfolgreich.

## Operativer Kandidat

Der tatsächliche bisherige Mengenleser in sab_odoo_purchase_project_status.py prüfte Artikel und UoM, jedoch nicht die gespeicherte Bedarfs-, Projekt-, Paket- und Verteileridentität der gezählten abgeschlossenen Lagerbewegung. Bei identischer Einheit konnte ein normaler Leseaufruf außerdem die gespeicherte Empfangssumme ohne Bewegungsauswertung übernehmen.

Für neu persistiert verfolgte Bestellzeilen wird jetzt die bestehende Zuordnungsvalidierung aufgerufen und jede nach nativen kommerziellen Empfangsregeln tatsächlich zählende Bewegung gegen den zugehörigen Auftrag, die Firma, den Artikel und die Materialidentität geprüft. Die zählende Retoure muss auf einen abgeschlossenen Zugang derselben Bestellzeile mit identischer Materialzuordnung zurückführen; ein fehlender direkter Retouren-Bestellzeilenlink ist bei eindeutigem Ursprung weiterhin zulässig. Expliziter freier Bestand darf keine Projektzuordnung tragen. Dies gilt auch bei identischer Einheit. Unverfolgter Altbestand und die native Behandlung nicht zählender bzw. noch offener Bewegungen bleiben unverändert. Kein Schreibzugriff auf Lagerbewegungen oder Buchungshistorie. Der Mengenleser ist bereits in Wareneingang, Bestellfortschritt und Drei-Wege-Abgleich eingebunden.

## Nachweise und Grenzen

Lokal neun isolierte Tests mit tatsächlichen originalen und Kandidaten-Methodenkörpern: Ausgang 19 fehlgeschlagene Assertions/Subtests, Kandidat 9/9 erfolgreich. Geprüft: richtige Teil-/Restlieferung, falsche/fehlende Projektidentitäten, Firma/Bestellzeile, Retourenursprung, freier Lagerbestand, Fehler der persistierten Zuordnung, gleiche Einheit und Altbestand. Python-Syntax des Kandidatenfragments und der neuen Testdatei erfolgreich. Git-Blob der lokal getesteten Testdatei 2e387b6de892f7b0112ec5f632be66d0a0300d6f; exakte getestete Methodenfragmente vor der Veröffentlichung gegen Git-Blob c16e4ce13b06a43ec3e8ce52df56e127b8dc14b3 (Kandidat) und 8286113229ecbea6c3f4a7c1d19ba81baeafa9f0 (Ausgang) verifiziert. Die bestehende native Teil-/Restlieferungsregression wird um eine ausschließlich lesende Fehlerinjektion des tatsächlich gebuchten synthetischen Moves erweitert. Noch kein neuer nativer CI-Nachweis.

GitHub-API verfügbar; direkter Git- und Odoo.sh-Zugang per DNS fehlgeschlagen. Chromium 144 tatsächlich gestartet, kein DOM der Odoo.sh-Zielseite innerhalb von 14 Sekunden, kein nutzbarer authentifizierter Browser, keine Build-ID/Enterprise-Protokolle, kein lokales Odoo. PR #1 verweist auf den Ausgangsstand; kein Merge. Keine Produktivdaten oder historischen Buchungen verändert.

Diese operative Sicherung ist noch keine Mehrfachallokation. Die 1:1-Erzeugung, gegenseitige Zuordnung, Move-Erzeugung, Retouren, Mindestbestands- und Rechnungszuordnung müssen zusammenhängend für mehrere Bedarfe je nativer Zeile umgestellt werden. Revisionsübergreifende Nachtragsabrechnung und Enterprise-Gesamtabnahme offen. Neue CI separat prüfen; keine Freigabe.
