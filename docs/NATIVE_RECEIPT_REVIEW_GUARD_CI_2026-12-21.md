# Native CI-Korrektur – Wareneingangs-Prüfstand 19.0.5.178.243

Ausgang `cb427f73c77773ac5d9e0697d0b57b50efe35a68`: Schnelltests 50805842997 success (2024 Python, 21 JS laut Joblogs), Community 50805842962 failure (0 Failures, 5 Errors von 444 nativen Tests). Zwei alte Manipulationsproben erzeugen geschlossene Dialogzeilen direkt, drei Verpackungs-/Rollenproben ändern die Einheit direkt; alle werden nun bereits vom neuen serverseitigen Guard erwartungsgemäß abgewiesen. Die Tests verlangen diese frühere Ablehnung und prüfen unverändert die unabhängige Buchungssperre mittels eng begrenzter Test-Injektion, die vor dem Buchungsaufruf endet. Keine Änderung der operativen Geschäftslogik, keine Abschwächung der Sperre oder Testauswahl. Acht isolierte Guard-Prüfungen lokal erfolgreich, Git-Blob des Guards identisch; Syntax der neuen Testfragmente bestanden. Native Kandidaten-CI und Enterprise/GUI offen. Aggregation weiterhin nicht umgesetzt; separate Diagnosen im fehlgeschlagenen Lauf nicht erreicht. Keine historische oder produktive Datenänderung.

## Konkreter Logbefund
[Community-Lauf 50805842962](https://github.com/spreyer-prog/sab-p/actions/runs/50805842962), Job 156791297228:
- TestSabStandardReceiptSecurity.test_receipt_entry_confirmed_overdelivery_keeps_other_rest
- TestSabStandardReceiptSecurity.test_receipt_entry_mixed_partial_rest_and_duplicate
- TestSabStandardStockUomBridge.test_receipt_entry_decimal_meter_remainder_uses_full_booking
- TestSabStandardStockUomBridge.test_receipt_entry_six_pack_uses_exact_pieces
- TestSabStandardStockUomBridge.test_receipt_entry_ten_meter_roll_uses_exact_meters

Die ersten beiden scheitern in create (Zeile 551), die letzten drei in write (Zeile 558) von sab_receipt_entry.py mit der vorgesehenen serverseitigen ValidationError. Das native Protokoll endet mit 0 failed, 5 error(s) of 444 tests. Die bisherigen Fehler-Injektionen waren nicht an den neuen Schutz angepasst. Kein Beleg für einen Fehler der normalen Liefermengenerfassung.

## Korrektur und Prüfgrenze
Die beiden nativen Testdateien behalten alle ursprünglichen Mengen-, Lager-, Kosten-, Snapshot-, Rollen- und Rechnungsprüfungen. Direkte unerlaubte Erzeugung und Einheitenänderung müssen jetzt ausdrücklich fehlschlagen und die geprüften Zeilen bzw. Einheit unverändert lassen. Nur zur Prüfung der zweiten, unabhängigen Buchungsgrenze wird im isolierten synthetischen Test die jeweilige Schreib-/Erzeugungsprüfung kurz gemockt; vor action_book ist der Guard wieder aktiv. Die absichtlich fehlerhaften Testdaten werden danach entfernt bzw. zurückgesetzt. Keine operative Ausnahme und kein Kontext-Bypass. Modulversion unverändert. Kein nativer Kandidatentest lokal möglich; die korrigierte native CI ist separat nachzuweisen. Lokale Guard-Blob-SHA 6aeeb3ff88e8d4c8d823be2d7642a41d7e64a305 entspricht dem Remote-Blob. Acht isolierte Prüfungen einschließlich Rückkehr des Guards nach Mock, normaler Erzeugung und normaler Inline-Bearbeitung bestanden. Nur die neuen Testfragmente wurden lokal syntaktisch kompiliert.

## Arbeitsumgebung
GitHub-Verbindung verfügbar; Ausgangs-SHA live gelesen. Direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144.0.7559.96 gestartet, Navigation ERR_BLOCKED_BY_ADMINISTRATOR; keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log erreichbar. Commitstatus ohne Einträge. Keine lokale Odoo-/PostgreSQL-Laufzeit. Offene PR Nr. 1 zur Branch-Rebase-Integration gelesen, keine Änderung daran. Externe Arbeitsstände nicht vollständig überprüfbar. Erwartete Ausgangs-SHA und Fast-forward müssen beim Veröffentlichen verbindlich geprüft werden.

## Nächster Schritt
Native CI des korrigierten Commits auswerten. Sobald der zuvor durch fünf Errors unterbrochene Lauf wieder vollständig läuft, die drei separaten Aggregationsnachweise und den strukturellen Mehrfachallokationsumbau weiterbearbeiten. Enterprise-/GUI-Gesamtabnahme bleibt offen. Kein Merge, kein Force-Push, kein Produktivzugriff, keine neue Automation.
