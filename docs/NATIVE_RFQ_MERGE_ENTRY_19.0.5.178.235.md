# Nativer Odoo-Zusammenführungseinstieg – 19.0.5.178.235

21.12.2026. Ausgang e8fce54443b5f037d05e07bb44106acf773df5ed, nur agent/leitfaden-gesamtstand.

## Ausgangsnachweis

- [Schnelltests 50691155221](https://github.com/spreyer-prog/sab-p/actions/runs/50691155221) und [Community 50691155223](https://github.com/spreyer-prog/sab-p/actions/runs/50691155223) abgeschlossen/success. Gelesene Joblogs: 1955 Python, 21 JS, 438 reguläre native Tests ohne Fehler, 8 PostgreSQL, 4 reale ORM-Parallelszenarien, beide Mindestbestandsproben und echte Materialmatrix-GUI PASS.
- Die getrennten Aggregationsdiagnosen bleiben KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1; der grüne reguläre Lauf ist keine vollständige Abnahme.

## Operative Integration

Der native Odoo-19-Einstieg purchase.order.action_merge gruppiert und verändert Bestellpositionen nach eigener Logik (https://raw.githubusercontent.com/odoo/odoo/19.0/addons/purchase/models/purchase_order.py, action_merge). Er darf nicht als alternative Route an der bereits abgesicherten SAB-P-Entwurfszusammenführung vorbeiführen. Insbesondere die native Mengenaddition und Löschung/Verlagerung von Zeilen kann mit der derzeitigen 1:1-Materialherkunft kollidieren. Im gelesenen SAB-P-Bestellcode war keine entsprechende Überschreibung vorhanden.

Der native Einstieg klassifiziert jetzt unter derselben Bestellkopfsperre und nach Cache-Aktualisierung. Ausschließlich SAB-P-Vorschläge gehen an die vorhandene operative Aktion action_sab_merge_selected_orders. Gemischte Standard-/SAB-P-Auswahlen werden vor Änderungen abgelehnt. Reine Standardauswahlen delegieren an Odoo; die Klassifikation hält auch hier die Kopfsperren, um einen gleichzeitigen Wechsel der SAB-P-Kennzeichnung zu verhindern. Bestehende Rollen-, Konditionen-, Historien-, Allokations- und Transaktionsprüfungen der SAB-P-Aktion werden wiederverwendet. Kein Versand, keine Freigabe und keine historische Neuzuordnung durch den neuen Einstieg.

## Prüfungen

Lokale isolierte Ausführung des tatsächlichen neuen Methodenkörpers mit Testdoppeln: 6/6 Tests bestanden; ohne die Überschreibung fünf fehlgeschlagene Assertions/Subtests. Syntax der lokal geprüften Methode und Testdatei bestanden. Vorhandene native Lifecycle-Regression erweitert (getrennte Kopfkonditionen, Abschnitt, gemischte Auswahl ohne Änderung sowie zulässige Zusammenführung mit anschließendem Wareneingang). Eine native Standard-Odoo-Regression ergänzt (2+3 Stück, ein nativer Standardentwurf). Die Kandidaten-CI muss diese nativen Tests erst ausführen. Kein lokal ausgeführter ORM-Test.

## Grenzen

GitHub-API verfügbar. Direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144.0.7559.96 tatsächlich gestartet, Branch-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log verfügbar; keine lokale Odoo/PostgreSQL-Laufzeit. Offener PR #1 vom Entwicklungsbranch, kein Merge. Isolierter Arbeitsstand auf dem gelesenen Commit, erwarteter Remote-HEAD vor Veröffentlichung zu prüfen. Keine Produktivdaten und keine zusätzliche Automation.

Die echte Mehrfachallokation projektbezogener Bestellpositionen ist nicht umgesetzt: native RFQ-Erzeugung, gegenseitige Bedarfslinks, Singleton-Allokationen und bewegungsbezogene Herkunft sind weiterhin gekoppelt. Eine bloße Mengenaddition würde die Zuordnung gefährden. Die zentrale 7→3-/2→1-Umsetzung und revisionsübergreifende Kundenabrechnung bleiben offen. Enterprise-/GUI-Gesamtabnahme fehlt.
