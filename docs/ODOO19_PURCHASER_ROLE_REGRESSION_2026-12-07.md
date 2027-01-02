# Odoo-19-Community: Einkauf ohne Vertriebsrolle und eingeschränkter Verkaufszugriff

Stand 07.12.2026. Ausgangs-HEAD `901dfb2225848b9024434cadefbcdd7b8c4b3c6c`, Modulversion `19.0.5.121.0`. Ausschließlich Test- und Dokumentationsänderungen auf `agent/leitfaden-gesamtstand`; keine Änderung installierter Rechte, Modelle, Bestell- oder Lagerhistorie.

## Tatsächlicher erster Community-Lauf

[GitHub Actions 47874491278](https://github.com/spreyer-prog/sab-p/actions/runs/47874491278) installierte das Modul auf einer neuen PostgreSQL-16-Testdatenbank mit Odoo 19 Community und führte 101 ausgewählte Tests aus: **2 fehlgeschlagen, 0 Errors** (Exitcode 1, 99 ohne gemeldeten Fehler). Beide Fehler traten vor der eigentlichen Einkaufsaktion auf:
- TestMaterialControl.test_38_pure_purchaser_can_replace_material_and_create_order_proposal: erwarteter AccessError beim Lesen des Verkaufsauftrags blieb aus.
- TestMaterialSupplierSelection.test_pure_purchaser_applies_choice_with_actual_actor_and_no_sales_access: dieselbe falsche Vorbedingung.

Die übrigen Tests meldeten keine Fehler. Die isolierten Schnelltests des Ausgangs-HEAD waren erfolgreich ([47874491201](https://github.com/spreyer-prog/sab-p/actions/runs/47874491201)). Es gibt keinen Odoo.sh-Commitstatus für diesen HEAD. Der übergebene ältere Odoo.sh-Build 43465180 ist kein aktueller Abnahmenachweis.

## Ursache und Korrektur

Die SAB-P-Einkaufsrolle impliziert stock.group_stock_user. Das offizielle Odoo-19-Modul sale_stock vergibt dieser Gruppe Lese- und Schreibzugriff auf sale.order und sale.order.line ([ACL-Quelle](https://github.com/odoo/odoo/blob/19.0/addons/sale_stock/security/ir.model.access.csv)). Fehlende Vertriebsgruppen sind daher nicht gleichbedeutend mit fehlenden Verkaufszugriffsrechten. Welche konkreten Änderungen durch weitere SAB-P-/Odoo-Regeln tatsächlich möglich sind, ist separat zu testen. Keine pauschale Einschränkung der Standard-Lagerrolle ohne Prüfung ihrer übrigen Funktionen.

Die beiden Tests bleiben inhaltlich erhalten und prüfen explizit einen reinen Einkäufer ohne Vertriebs-, Projektleitungs-, Administrator- und Bestellfreigeberrolle. In der Testdatenbank werden für den jeweiligen Testbenutzer globale Record Rules erzeugt, die Zugriff auf Verkaufsaufträge und deren Positionen sperren. Die verweigerten Lese- und Schreibzugriffe müssen tatsächlich einen AccessError auslösen, bevor der Materialänderungs-/Lieferantendialog geprüft wird. Globale Regeln werden mit vorhandenen Regeln UND-verknüpft; andere Benutzer bleiben durch die Regel unbeschränkt. Diese Regeln werden nur innerhalb der Odoo-TransactionCase-Tests erzeugt und nicht als Modul-Sicherheitsdaten ausgeliefert. Die eigentlichen Assertions zu Einkauf, Bestellverknüpfungen, Preisen und tatsächlichem Bearbeiter bleiben unverändert.

Zusätzlich wird jeder der beiden Abläufe mit dem unveränderten Standard-Einkäufer ohne künstliche Sperre getestet. Damit sind sowohl die native Rollenrealität als auch der eingeschränkte Zugriff abgedeckt. Die dynamische CI-Auswahl sollte nun 103 Odoo-Testmethoden enthalten.

## Lokale Prüfung / Grenzen

Syntax der neuen Test-Hilfsdatei und der neuen isolierten Tests geprüft, drei isolierte Fixture-Tests bestanden. Der vollständige Checkout ist in dieser Umgebung wegen fehlendem direkten GitHub-Netzwerkzugriff nicht möglich; die Repository-Dateien wurden über die GitHub-Verbindung gelesen und gezielt ergänzt. Vollständige Syntaxprüfung und Odoo-Ausführung erfolgen auf dem neuen Commit in GitHub Actions. Das lokale Fixture-Mock beweist keine Odoo-Record-Rule-Wirkung; diese muss der echte Datenbanklauf zeigen.

## Weitere Befunde und offene Abnahme

Der Community-Log meldet vier Odoo-Warnungen zu nicht durchsuchbaren Zwischenfeldern in den Ampel-Related-Abhängigkeiten (sab.project.bom.line.sab_signal_product_id und sab.bom.material.group.odoo_product_id). Kein Testfehler, aber mögliche fehlerhafte Aktualisierung der Anzeige bei Stammdatenänderungen. Separat mit Odoo-Cache-/Stammdatenwechseltest prüfen, bevor das Verhalten geändert wird. Persistente Gelb-/Rot-Freigabe, Bestellsperren und Mindestbestandsauffüllung bleiben offen. Erst der neue Lauf kann die tatsächliche Funktion der beiden Rollenfälle nachweisen; Community ersetzt weder Enterprise noch Odoo.sh-Upgrade.
