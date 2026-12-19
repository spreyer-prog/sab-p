# Verbindlicher Materialdialog in der nativen Bestellung – 16.12.2026

Ausschließlich Entwicklungsbranch agent/leitfaden-gesamtstand. Ausgangs-SHA 37c983e96dc26f07492402d890fd51de8bfc862e, Modul 19.0.5.178.143.

## Tatsächlicher Befund und Korrektur (Benutzerpunkt 13)

Die bereits vorhandene Aktion Artikel ergänzen öffnete den Wizard sab.native.stock.extra ohne vorbelegte Verwendung. Die beiden nativen Odoo-Listencontrols Produkt hinzufügen und Katalog blieben aber parallel sichtbar. Im tatsächlich gelesenen Odoo-19-Quellcode (purchase_order_line.py, purchase_order.py) kann der Katalog unmittelbar vorhandene Mengen ändern, Zeilen löschen oder neue Zeilen erstellen. Die bestehende Freigabesicherung unklassifizierter Entwürfe bleibt notwendig, löst aber die verlangte Bedienung nicht.

- In SAB-P-Bestellungen beide generischen Produktkontrollen ausblenden; an gleicher Stelle Artikel ergänzen nur für Einkaufsrolle im Entwurf. Header-Aktion und bestehender Wizard bleiben.
- Native Katalogaktion für SAB-P zum vorhandenen, rollen- und statusgeprüften Wizard umleiten. Verwendung ist bewusst leer, Artikel und Bestellmenge werden nicht automatisch erzeugt.
- Veraltete oder direkt adressierte Katalog-Mengenänderungen für SAB-P serverseitig zurückweisen; keine Änderung an den normalen Materialbearbeitungsaktionen.
- Reguläre native Bestellungen, Text/Abschnitt und vorhandene Freigabesicherung bleiben unverändert. Kein Eingriff in historische Bestellungen, keine neue Migration oder Änderung der Preis-/Lager-/NTG-Logik.
- Bewusste Grenze: direkte ORM-Entwurfsanlagen bleiben wie bisher möglich und unterliegen der vorhandenen Freigabesicherung; die operative GUI wird auf den expliziten Dialog geführt. Nicht als komplette Umsetzung des Nachtrags- und Abrechnungsprozesses melden.

## Nachweise und Grenzen

Schnelltests des Ausgangscommits 49811458568 (1.419 einschließlich 6 übersprungen; JavaScript success), Community 49811458584 (387 native Tests fehlerfrei, 5 PostgreSQL-Tests, beide Mindestbestandsproben PASS). Beide Aggregationsproben bestätigen bekannte 7→3- und 2→1-Fehler, keine fachliche Abnahme.

Sechs lokale isolierte Tests mit den tatsächlichen Kandidatenmethoden und XML-Ausschnitten bestanden, Syntaxprüfung dieser Ausschnitte erfolgreich. Keine lokale Odoo-Laufzeit. Eine zusätzliche native Regression prüft die drei Einstiege, die leere Verwendung, fehlende Mutation, native Katalogsperre, kompilierte View und unveränderte normale Odoo-Bestellung. Die neue Integration muss nach dem Push nachgewiesen werden. Kein GUI-/Rollen- oder Enterprise-Nachweis.

GitHub-API verfügbar; direkter Git-Zugang und Odoo.sh-DNS fehlen. Chromium gestartet, nach 15 Sekunden kein DOM; keine authentifizierte Sitzung oder Build-ID, keine Enterprise-Logs. Kein Zugriff auf produktive oder historische Daten.

Nächste Kernarbeit: persistente mengenbezogene Mehrfachallokation als zusammenhängendes operatives Paket. Keine vollständige Abnahme.
