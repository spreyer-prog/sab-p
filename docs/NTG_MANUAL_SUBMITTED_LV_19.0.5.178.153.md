# 17.12.2026 – Manueller neuer NTG trotz mitgesendetem LV-Code (19.0.5.178.153)

Ausgangs-SHA `c73c53224b5da55fd9c9bd29528310016f6b89e9`, ausschließlich `agent/leitfaden-gesamtstand`.

## Tatsächlich nachgewiesener Ausgangsstand

- [Schnelltests 49935745036](https://github.com/spreyer-prog/sab-p/actions/runs/49935745036) completed/success, gelesenes Python-Joblog 153910636440: 1460 Tests; JavaScript-Job success.
- [Community 49935745110](https://github.com/spreyer-prog/sab-p/actions/runs/49935745110) completed/success; gelesenes Joblog 153910636499: 0 failures, 0 errors of 391 echten Odoo-Tests, einschließlich Start der Wareneingangskorrektur `test_receipt_correction_native_booking_and_automatic_reopening`. Fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Getrennte Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Keine vollständige Abnahme.
- Direktes Git/DNS nicht verfügbar. Chromium 144.0.7559.96 tatsächlich gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung/aktuelle Build-ID/Enterprise-Protokolle; keine Odoo.sh-Statusmeldung am Ausgangscommit. GitHub-API verfügbar, isolierter SHA-basierter Arbeitsstand, kein lokaler vollständiger Odoo-Checkout oder PostgreSQL. Vorhandener PR #1 unangetastet.

## Fehler und operative Korrektur

Der bereits vorhandene Positionsnormalisierer `_sab_apply_project_position` interpretiert die explizite NTG-Kennzeichnung mit mitgesendetem alten LV-Code (z. B. 1.1.1) als **neuen NTG**. Der bisherige Schreibguard aktivierte die aktuelle NTG-Rechenversion dagegen nur, wenn der Code leer oder die Auswahl bereits new_ntg war. Die Altentwurfszeile konnte daher unter einer neuen NTG-Nummer die alte Rechenversion behalten. Dasselbe Problem bei neuer Anlage mit einem explizit mitgeführten alten Versionsflag. Beide Entscheidungen jetzt konsistent; bereits nummerierte NTG-Wiederverwendung, neue LV, Bauteil-Unterpositionen und freigegebene/bereits preisgebundene Altzeilen behalten ihre bisherigen Regeln. Der bereits vorhandene Projektlock, Savepoint, Rollen-/Preisregisterschutz und die NTG-Nummerierung bleiben erhalten. Keine Umrechnung alter Belege, keine Änderung der Zuschlagshöhe, keine Freigabe zur direkten Umklassifizierung preisgebundener Zeilen.

## Tests

18 lokale isolierte Methodenkörperprüfungen (7 Schreib-, 9 Anlage-, 2 Normalisierungsprüfungen) erfolgreich; Ausgang sieben fehlgeschlagene Subfälle (darunter eine isolierte Vorprüfungs-/Zugriffsgrenze, **kein Nachweis** einer nativen ACL-Lücke). Quelltextgleichheit der lokal rekonstruierten Kandidatenmethoden und des Normalisierers mit dem veröffentlichten Kandidaten über Längen-/Inhaltsprüfsummen abgeglichen. Syntax der lokalen Ausschnitte und der beiden neuen nativen Testmethoden geprüft. Fünf isolierte Repository-Testmethoden ergänzt. Zwei native Regressionen ergänzt (LV/Schaltplan, Erzeugung und Speichern, vorhandener Legacy-NTG bleibt erhalten). Synthetischer Faktor 1,20: erwartete neue Einheit 96,67 EUR statt 80,56 EUR, drei Stück 290,01 EUR; bestehender Preis unverändert. **Diese nativen Sollwerte sind noch kein Kandidaten-CI- oder GUI-Nachweis.** Der konkrete historische GUI-Beleg A26.0008-04 wurde nicht geöffnet oder verändert.

Keine historische oder produktive Datenänderung, kein Merge/Force-Push. Projektaggregation und verbindliche Revisionsabrechnung bleiben offen. Nächster konkreter Schritt: native Kandidatenregression und unveränderte Preisregister prüfen; operative Mehrfachallokation bei nativer Bestellung und Lageranbindung bleibt zentraler offener Umbau.
