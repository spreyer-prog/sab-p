# Projektübersicht – Bedarfseinheiten in nativen Bestellmengen (12.12.2026)

Ausgang: `c5fccae0d7392baf8d296b43cc105eba634748ee`, Version 19.0.5.178.40.
Nur Entwicklungsbranch, isolierter SHA-basierter Kandidat, kein Merge/Force-Push,
keine Datenmigration, keine Änderung von Lager-, Bestell- oder Rechnungsdaten.

## Operative Korrektur

Die vorhandene Projektübersicht hat Mengen der nativen Bestellposition in
Bestelleinheit (Pack/Rolle) als Mengen der Materialanforderung (Stück/Meter)
verwendet. Der EK-Wert und Beschaffungsfortschritt waren dadurch zu niedrig.
Die aktive `_compute_procurement_overview` rechnet Bestellmengen jetzt mit der
vorhandenen Produkt-/Referenzeinheitenprüfung in die Bedarfseinheit um.
Bei abweichender Verpackungseinheit und lagerbewegungsbasierter Empfangsmenge
werden die nach nativer Odoo-19-Empfangslogik zählenden abgeschlossenen Bewegungen
direkt in die Bedarfseinheit konvertiert. Kein Rückrechnen der gerundeten
Packanzeige (0,67 × 6 = 4,02) als physische Menge. Native Berechnungsregeln zu
Retouren, Dropshipping und Erstattungskennzeichnung bleiben erhalten.
Manuelle kommerzielle Empfangsmengen sowie identische Einheiten verwenden
weiterhin die native Empfangsmenge. Keine Änderung der Lagerbrücke.
Die Anzeige ist der auf den Bedarf begrenzte kommerzielle Bestellfortschritt
bewertet mit dem Bedarf-EK, kein Bestandsnachweis oder neuer Ist-Buchwert.
Physische Verfügbarkeit bleibt ausschließlich auf den vorhandenen
Reservierungs-/Kommissionierungswerten aufgebaut. Legacy-Bestellungen bleiben
unverändert. Kein sudo, keine neuen Rechte; inkompatible Einheiten oder fremde
Artikel werden nicht als gültige Mengen interpretiert.

## Nachweise und Grenzen

* Aktuelle Ausgangs-CI 48928004933 und 48928004940: success; tatsächlich gelesener
  nativer Log: 312 Tests, 0 failed/0 errors, 5 PostgreSQL-Tests, 2 Mindestbestands-
  Solltests erfolgreich. Aggregationsdiagnose weiterhin 7 statt 3.
* 15 isolierte lokale Python-Funktionsprüfungen des Kandidatenhelpers bestanden
  (synthetische Einheiten und Bewegungen, keine Odoo-Laufzeit).
* Zwei zusätzliche native Regressionen im bereits verpflichtend ausgewählten
  TestSabStandardStockUomBridge: Sechserpack mit 2+4 Zugang und 2 Retoure,
  Zehnmeterrolle mit Teil-/Vollzugang und Retoure; Projektmengen und EK-Werte
  jeweils vor/nach der Buchung, unveränderte Angebots-/Technikreferenzen.
  Neue Community-CI und Rollen-/GUI-Abnahme zum Veröffentlichungszeitpunkt offen.
* Odoo.sh-DNS-Auflösung fehlgeschlagen, authentifizierte Browsersteuerung,
  Build-ID und Logs nicht nachgewiesen; kein lokales Odoo/PostgreSQL.
* Native Aggregation, separate Rechnungsallokationen, alle noch offenen
  Mindestbestandsfälle und historische Korrekturabläufe bleiben offen. Diese
  Änderung ersetzt keinen der erforderlichen Nachweise.
