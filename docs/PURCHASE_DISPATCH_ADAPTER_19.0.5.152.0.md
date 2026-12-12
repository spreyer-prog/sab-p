# Gesperrter Odoo-Belegadapter 19.0.5.152.0 – 09.12.2026

Ausgangs-HEAD `2af05b85fa34825ea8a583515398b8732a2ce76b`. Beide GitHub-Workflows erfolgreich; kein Odoo.sh-Commitstatus.

## Implementierung

Private Methode `purchase.order._sab_locked_dispatch_document_snapshot()` liefert Gruppenschlüssel, Signal-Digest und kaufmännischen Beleg-Digest aus derselben vollständigen Bestellmitgliedschaft innerhalb des bestehenden Sperr-/Savepoint-Verfahrens. Für die zusätzliche Belegaufnahme werden ORM-Caches erneut invalidiert und die Leserechte der Positionen erneut geprüft. Alle Anzeigezeilen werden in den Beleg-Digest einbezogen, nicht in den Mengen-Digest. Der alte Rückgabevertrag bleibt unverändert.

Der Feldadapter wurde gegen die öffentlich zugänglichen Odoo-19.0-Modelle purchase.order, purchase.order.line und purchase_stock geprüft: unter anderem `note` (nicht notes), `dest_address_id`, `product_uom_id`, `tax_ids`, `product_qty`. Leere Odoo-Relationen, Texte und UTC-Datumswerte werden explizit normalisiert; keine stillen Feldalias-Fallbacks, keine sudo-Abfrage. Kein neues ORM-Feld, keine Migration, keine operative Versand- oder Bestelländerung, keine zweite Technikfreigabe.

## Tests und Grenzen

7 isolierte Tests mit realem Beleg-Digest und simulierten ORM-/Sperrpfaden bestanden; lokale Syntaxprüfung der beiden geänderten Modellmodule, des neuen Testmoduls und der zwei ergänzten Odoo-Testmethoden bestanden. Die neue Odoo-Integration muss noch ausgeführt werden. Nicht veröffentlichte parallele Arbeitsstände sind nicht einsehbar. Lokal keine Odoo-/PostgreSQL-/Docker-Laufzeit und kein direkter Git-Netzwerkzugriff; GitHub-API verfügbar. Keine Produktivdaten.

Kopf-/Positionssperren sind kein Nachweis gesperrter Steuer-M2M-Relationen oder referenzierter Stammdaten. Der v1-Wertevertrag enthält weder Benutzer/Bestellstatus/Bestätigungsdatum noch alle Berichtskontext- und Übersetzungsabhängigkeiten; dies ist keine vollständige PDF- oder Versandfreigabe. Preis-/Text-Rückänderungen können denselben Digest ergeben. Keine Genehmigungsentscheidung, Queue-Bindung oder SMTP-Grenze implementiert. Die Odoo-19.0-Quellprüfung ersetzt nicht das gepinnte Community-Image oder Enterprise-Upgrade.

## Nächster Schritt

Versandumschlag (konkrete Empfänger, Mailinhalt und tatsächliche Anlagenbytes) kanonisch erfassen; anschließend geschützte persistente Bindung und finale Prüfung einschließlich aktueller Gruppenentscheidungen und paralleler Änderungen. Vor Aktivierung Retry-/Altmail-/Teilversandfälle und Standardbestellungen prüfen.
