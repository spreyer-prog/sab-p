# CI-Korrektur zum nativen Bestellursprung – 21.12.2026

Ausgang: `d5cb0ae5f795952a35c04597d87b1aa11855761d`, Modul 19.0.5.178.239; ausschließlich `agent/leitfaden-gesamtstand`.

- Schnelltests 50738939796: failure. Job 156569429566: 1985 ausgeführte Python-Tests, sechs Errors (AttributeError: Records besitzt keine Methode _sab_native_project_refs). Syntax und separater JavaScript-Job erfolgreich.
- Community 50738939791: success; Job 156569429305: 444 reguläre native Tests ohne Fehler, 8 PostgreSQL-Tests. Separate Diagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine fachliche Aggregationsabnahme.
- Ursache der sechs Schnelltestfehler: bestehendes isoliertes Testdouble kennt die in .239 neu aufgerufene Modellmethode nicht. Testdouble führt jetzt den tatsächlichen Methodenkörper aus sab_odoo_purchase_bridge.py mittels AST aus. Kein Stub mit festem Rückgabewert, keine Änderung der bisherigen Assertions, keine Tests deaktiviert.
- Neue zusätzliche Regression: zwei Projekte beim gleichen Lieferanten, ein Projekt ohne Nummer; origin enthält beide Referenzen, beide Projekt- und Bedarfslinks sowie Mengen 3 und 2 bleiben erhalten. Dies prüft die Herkunft, nicht die noch offene Zeilenaggregation.
- Lokal mit aus dem SHA-gelesenen Methoden rekonstruierten Ausschnitten: unveränderte Testdatei (Blob e543deb889e9954a8d405a78830efe4ba7c5bb60) reproduziert 6 Errors; Kandidat 7/7 erfolgreich, Syntax erfolgreich. Kandidatenblob 62a8bf219169318bd8304ae3cc00d9dac7828544 entspricht lokal geprüfter Datei. Kein vollständiger lokaler Checkout oder Odoo/PostgreSQL.
- Chromium 144 tatsächlich gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Direkter Git- und Odoo.sh-Zugriff DNS-Fehler, GitHub-API verfügbar. Keine authentifizierte Odoo.sh-Sitzung, keine Build-ID/Logs; keine Odoo.sh-Statuseinträge für Ausgangs-SHA.
- Keine Änderung operativer Methoden oder Modulversion, keine historischen oder produktiven Datenänderungen, kein Merge/Force-Push. Kandidaten-CI separat zu prüfen. Nächster operativer Schwerpunkt weiterhin durchgängige Mehrfachallokation; keine unsichere Teilaktivierung.
