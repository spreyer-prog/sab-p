# Versandaufnahme – ORM-/ACL-Regressionen 19.0.5.156.0 – 09.12.2026

Ausgangs-HEAD `9d184ff3d3ce14d23069442036a6bce697550584`: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48249580246) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48249580222) erfolgreich. Im Community-Job-Log: 0 failed, 0 error(s) of 173 tests. Kein Odoo.sh-Commitstatus. Der Registry-Start meldet die erwartete Warnung über fehlende ACL für `sab.purchase.dispatch.binding`. Keine allgemeine Leseberechtigung hinzufügen, nur um diese Warnung zu unterdrücken. Eine zusätzliche Übersetzungswarnung in `sab_purchase_bulk_and_merge.py` ist vorhanden, außerhalb dieses Testpakets.

## Neues Testpaket

Fünf echte Odoo-TransactionCase-Testmethoden registriert: keine öffentliche ACL auch für Einkaufs-, Einkaufsleitungs- und GF-Rollen; generische Mutation trotz sudo und Kontext verboten; SQL-Eindeutigkeit pro Mail inklusive Savepoint; Fortbestand des Snapshots nach nativem Mail-Unlink; private Capture-Methode lehnt normale Odoo-Bestellung ab. Für die Persistenztests wird ausschließlich im isolierten Test eine interne Fixture über die Basisklassen-create-Methode erzeugt; das beweist keine gültige Lieferantenversand-Herkunft. Keine E-Mail wird gesendet. Die native Unlink-Prüfung ist nicht der SMTP-Auto-Delete-Pfad. Keine neue operative Modelllogik, ACL oder Änderung bestehender Geschäftsdatensätze.

Lokale Syntaxprüfung der neuen Testdatei bestanden; die Odoo-Tests sind noch nicht ausgeführt. Odoo/PostgreSQL/Docker lokal nicht vorhanden. Echte Odoo.sh-Abnahme und Upgrade bleiben offen. Nicht veröffentlichte parallele Arbeitsstände nicht einsehbar.

Nächster Schritt: neuen Community-Lauf prüfen, dann positive Capture-Integration mit echtem offenem SAB-P-Bestellkontext und expliziter vertrauenswürdiger Lieferantenversand-Herkunft. Keine Freigabe aus einem Kontextflag, Betreff, Template oder beliebigem purchase.order-Bezug ableiten. Vor operativer Sperre aktuelle PDF-Anlagen, Queue-Splitting, Retry/Teilversand, Mail-/Anlagensperren und SMTP-Transaktionen nachweisen.
