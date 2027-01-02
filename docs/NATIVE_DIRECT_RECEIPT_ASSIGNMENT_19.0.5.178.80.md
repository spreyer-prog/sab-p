# SAB-P 19.0.5.178.80 – Schutz der tatsächlichen direkten Wareneingangszuordnung

Ausgang: `88c041140ee4090b43f1a86c4bce988a4093b12c`, Version 19.0.5.178.79. GitHub-Schnelltests 49163463499 und Community-Integration 49163463511 success. Gelesene Logs: 1017 Python-Tests (3 übersprungen), 348 native Odoo-Tests ohne Fehler, 5 PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Die getrennte native Aggregationsprobe ist weiterhin rot: 7 statt 3.

## Änderung

Die operative Erfassungsmaske 178.79 prüfte die vier Zuordnungsfelder nur bei mehreren offenen Bewegungen. Eine einzelne Bewegung mit verlorener Bedarfszuordnung konnte diese Prüfung umgehen; die native Lagerbrücke überspringt Bewegungen ohne Materialanforderung. Das ist eine aus dem tatsächlichen Quellcode abgeleitete Fehlerkette, noch kein Nachweis eines historisch falsch gebuchten Belegs.

Ein gemeinsamer Validator prüft nun jede offene direkte Bewegung der Buchungsmaske, auch bei nur einer Bewegung, und den nativen direkten SAB-P-Lieferanteneingang vor und nach der eigentlichen Lagerbuchung. Er vergleicht Bestellposition, rückwärtigen Bedarfslink, Produkt, Firma, Projekt, Beschaffungspaket und Schrank. Fehlende/widersprüchliche Zuordnung sperrt die Buchung, statt Projektbedarf als freien Bestand zu behandeln. Übereinstimmend leere Zuordnungen bleiben für reguläre freie Lagerartikel zulässig; deren bestehende spezielle Prüfung bleibt wirksam. Kein automatisches Rekonstruieren, keine Migration oder Änderung historischer Bewegungen. Die Prüfung umfasst bewusst nur das vorhandene Einzelbedarfsmodell, keine Freischaltung von Mehrfachallokationen. Retouren und interne Bewegungen werden durch die vorhandenen gesonderten Abläufe behandelt.

## Nachweise und Grenzen

11 lokale isolierte Tests des neuen tatsächlich eingebundenen Validators (fehlende/fremde Zuordnung, Rücklink, Firma, Produkt, freier Lagerbestand, legitimer Altfall ohne Schrank) bestanden; Syntax des Helpers und seiner Testdatei geprüft. Native Regression in TestSabStandardPurchaseBridge ergänzt: fehlende Zuordnung bei einer offenen synthetischen Bewegung, Wizard und nativer Buchungsweg, danach korrekte Buchung derselben Bewegung ohne Rechnung, keine Lager-/Journaländerung beim Fehler. Native Kandidaten-CI und GUI/Rollenprüfung separat erforderlich.

GitHub-API verfügbar; direkter Git-Checkout scheitert an DNS. Chromium/Playwright gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder install.log/odoo.log verfügbar. Lokales Odoo/PostgreSQL nicht verfügbar. SHA-basierte isolierte Bearbeitung; keine Änderungen an main, kein Merge/Force-Push, keine Produktivdaten, keine neue Automation.

## Weiter offen

Die Bestellaggregation unterschiedlicher Bedarfe, die verbindliche revisionsübergreifende Abrechnung, Kundenlieferscheine und die vollständige GUI-/Odoo.sh-Abnahme bleiben offen. Die neue Einzelbedarfsprüfung muss bei der echten Aggregationsintegration durch eine geprüfte mengenbezogene Mehrfachallokation erweitert werden; niemals pauschal deaktivieren.
