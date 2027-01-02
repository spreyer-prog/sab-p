# 19.0.5.178.99 – native Lagerzusatz-Zusammenführung

Ausgang c35ae727770a969c875bd8c6f31a5b6501d76a6e, 19.0.5.178.98. Schnelltests 49340234272 success, Community 49340234285 failure. Tatsächlich gelesener Job 151833164291: 0 failed, 1 error(s) of 365 tests. TestSabStandardPurchaseBridge.test_explicit_free_stock_extra_native_receipt_and_return bricht beim Verschieben einer freien Lagerzeile in den kompatiblen Entwurf ab: sab_free_stock_aggregation.py, relocate_free_stock_draft_line, „Beim Zusammenführen würden sich Bestellkonditionen eines Lagerartikels ändern.“ Kein neuer Nachweis der Projektaggregation, da die reguläre Suite zuvor abbrach.

## Korrekturkandidat

Der gelesene native Odoo-19-Code in addons/purchase/models/purchase_order_line.py berechnet Preis, Namen und Termin bei Änderung der Bestell-/Firmen-/Lieferantenbeziehung neu und besitzt dafür die native Kontextgrenze skip_uom_conversion. Diese ist ein konkret belegter möglicher Mechanismus; der alte Log nennt das tatsächlich abweichende Feld nicht. Der private, bereits unter Kopf-/Mitgliedschaftssperren und exakter serverseitiger Schreibautorisierung ausgeführte Wechsel des Bestellkopfs verwendet diese native Berechnungsgrenze ausschließlich für das einzelne order_id-write und dessen Flush. Nachprüfung ohne die Kontextänderung und unveränderter vollständiger Konditions-/Betragsvergleich bleiben verbindlich. Unerwartete Preis-/Steueränderungen rollen weiterhin zurück. Keine neue RPC-Berechtigung, keine Änderung der Projektmaterialidentität, keine gebuchten Bestellungen betroffen.

Lokale Prüfung: SHA-identische Ausgangsmethode, Kandidatenblob 1031edcfbe9663d27c656aad41e820906d596639; 4 gezielte isolierte Prüfungen mit Modelldoppeln (Ausgang: 1 Fehler), erweiterte bestehende 12 Relokations-/Aggregationsprüfungen erfolgreich (Testblob 682cf16a462e60623df55aab030d2c77a3b75bfd), Python-Syntax der lokal geprüften Dateien erfolgreich. Nativer bestehender End-to-End-Test mit unterschiedlichen Bestelldaten und identisch explizit gesetztem Liefertermin präzisiert. Native Kandidaten-CI noch nachweisen; kein lokales Odoo. Keine Aussage über die tatsächliche Abweichung im historischen Test ohne erneuten Lauf.

## Umgebung und Grenzen

GitHub-API erreichbar, direkte DNS-Auflösung github.com/www.odoo.sh fehlgeschlagen; Chromium vorhanden, kein bestätigter authentifizierter Browser/Build/Logzugriff. Frühere parallele Entwicklungsautomation deaktiviert laut Aufgabenübersicht. Isolierte SHA-basierte Bearbeitung, erwarteter HEAD vor Branch-Update geprüft, kein Force, kein Merge nach main, keine historischen oder Produktivdaten geändert.

Projektübergreifende Mehrfachzuordnung (P00130, sieben auf drei Zeilen) bleibt offen. Priorität nach erfolgreicher nativer Regression: operative Projektaggregation mit vollständiger Zuordnung und Wareneingangs-/Retouren-/Rechnungsabgleich; keine weitere rein kosmetische Gruppierung. Odoo.sh/GUI-Abnahme bleibt separat offen.
