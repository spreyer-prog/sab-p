# Artikel-Ampel: isolierter Entscheidungskern und Integrationsvertrag

Ausgangs-HEAD: fbd1483952ac4b89761c270f93737eb0a1682f2d; Modulversion 19.0.5.120.0. Dieses Paket ändert keine Odoo-Modelle, Views, Zugriffsrechte, Bestellungen, Mengen oder Lagerbuchungen im laufenden System. Der neue reine Python-Helfer ist noch nicht im ORM eingebunden. Die Modulversion bleibt deshalb unverändert.

## Fachlicher Kern

- Grün: keine zusätzliche Artikelgenehmigung.
- Gelb: Grenzwert je Bestellposition, einschließlich exakt gleicher Menge frei; darüber Einkaufsleitung oder Geschäftsführung.
- Rot: jede positive Menge benötigt die Geschäftsführung. Einkaufsleitung zusätzlich informieren (noch im ORM umzusetzen).
- Fehlende Ampel, nicht endliche oder negative Mengen, Nullmengen bei Materialpositionen und ungültige gelbe Grenzwerte werden nicht als Freigabe gewertet.
- Begründung erforderlich; allgemeine Bestellfreigabe ist keine Artikelgenehmigung.
- Vergleiche nach Umrechnung in die Referenzeinheit des Produkts, ohne Überschreitungen wegzurunden; Text-/Abschnittspositionen werden vom ORM vorab getrennt behandelt.
- Freigabeschlüssel enthält Unternehmen, Bestellung, Bestellposition, Produkt, Bestell- und Referenzeinheit, Mengen, Ampel, gelben Grenzwert und monotone Revisionen. Wiederherstellen eines alten Wertes darf keine alte Freigabe reaktivieren. Der Schlüssel ist kein Berechtigungsnachweis und darf nicht als RPC-Parameter vertraut werden.

## Integrationsvertrag (noch offen)

1. Geschützte persistente Anträge und Entscheidungen pro Bestellposition, Pflichtbegründung, tatsächliche Benutzer-/Zeitdaten, unveränderliche abgeschlossene Entscheidungen. Aktuelle Freigabe ausschließlich aus serverseitig bestimmten Daten und einem geschützten Datensatz prüfen. Keine Freigabe durch bloßen Kontextschlüssel. Revisionen bei fachlich relevanten Änderungen und Regeländerungen unter Sperre erhöhen; bestehende Historie nicht verändern.
2. Rollen aus den bereits definierten Gruppen in security/sab_purchase_signal_security.xml ableiten, Unternehmenszugriff prüfen, Benachrichtigung der Einkaufsleitung bei Rot. Entscheidungen und Statuswechsel nicht über direkte ORM-Schreibrechte freigeben.
3. Serverprüfung vor bindender Bestellung, Lieferantenversand und Druck durch alle Pfade, nicht nur den UI-Knopf. Reale E-Mail-Komposition/Versand und Berichtsausgabe separat absichern; auch direkte create/write, Änderung von Bestellpositionen, Zusammenführung und Änderung von Ampelstammdaten prüfen. Vorhandene gewöhnliche Odoo-Bestellungen und historische Buchungen nicht rückwirkend sperren oder umschreiben. Keine zweite Technikfreigabe.
4. Reihenfolge von Sperren und Aktualisierung gegen gleichzeitige Änderungen testen; Rollen-, Mengen-, Einheiten-, Ablehnungs-, Wiederholungs- und Unternehmensfälle als echte Odoo-Transaktionstests ausführen.

## Neuer Quellcodebefund

sab_odoo_purchase_approval.py prüft die allgemeine Bestellfreigaberolle, nicht die Artikelgenehmigung. sab_odoo_purchase_action_security.py prüft in action_rfq_send und print_quotation die Einkaufsrolle, nicht die Artikelgenehmigung. sab_odoo_purchase_approver_edit_security.py verwendet im write-Guard einen vom Aufrufer setzbaren Kontextwert sab_purchase_approval_transition. Ob damit der gesamte Odoo-ORM-Pfad tatsächlich umgangen werden kann, ist ein noch zu reproduzierender Sicherheitsverdacht, kein nachgewiesener Datenbankangriff. Ein Regressionstest muss mit einem echten reinen Freigeber einen gefälschten Kontext und direkte write-Aufrufe prüfen, bevor eine robuste serverinterne Übergangssperre eingebunden wird. sab_purchase_bulk_and_merge.py ruft button_confirm/button_approve auf; Sammelaktionen und geänderte order_id müssen neue Artikel-Freigaben verlangen. Diese Pfade sind im Integrationspaket zusammen zu prüfen.

## Nachweis

15 isolierte Python-Tests und Python-Kompilierung lokal erfolgreich. Reproduzierbar: python -m unittest discover -s addons/sab_project/tools -p test_purchase_signal_policy.py -v . Der Helfer und seine Tests sind von Mindestbestandspaket und laufender Odoo-Integration unabhängig. Keine Odoo-Datenbank oder Registry benutzt. GitHub CI für den neuen Commit und der echte Odoo.sh-Build sind separat zu prüfen. Das alte Log zu Build 43465180 (3 failures, 6 errors) ist kein aktueller Buildnachweis.
