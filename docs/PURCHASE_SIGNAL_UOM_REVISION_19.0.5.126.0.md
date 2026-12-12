# Artikel-Ampel – Mengeneinheitenrevision 19.0.5.126.0

## Umsetzung am 08.12.2026

Ausgangs-HEAD: d2c820563866684d991708b6af4e604b8d12ce8d. [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/47959713000) und [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/47959712955) erfolgreich. Kein Odoo.sh-Commitstatus.

Die native Mengeneinheit uom.uom erhält eine systemseitig vergebene Revision. Explizite Änderungen von relative_factor oder relative_uom_id erhöhen die Revision nach Zugriffsprüfung, Zeilensperre und Cache-Aktualisierung. Auch die Rückänderung erhöht sie erneut. Unveränderte Werte und fachfremde Änderungen erhöhen sie nicht. Neue und kopierte Einheiten beginnen bei 1; direkte Revisionsschreibversuche werden abgewiesen.

Der schreibgeschützte Resolver _sab_signal_revision_chain liefert die Folge aus ID und Revision der Einheit sowie aller übergeordneten Referenzeinheiten. Damit kann eine zukünftige Genehmigung auch dann veralten, wenn sich nur eine gemeinsam verwendete übergeordnete Verpackungsdefinition ändert. Eine Massenänderung der Revisionen sämtlicher Untereinheiten ist dafür nicht nötig. Der Resolver ist noch keine Freigabeprüfung und aktualisiert keine Bestellungen.

## Nachweis und Abnahmegrenzen

- Die drei neuen Python-Dateien wurden im isolierten Arbeitsverzeichnis erfolgreich mit compileall kompiliert. Vier isolierte unittest-Methoden bestanden. Git-Blob-SHAs aller drei neuen Dateien entsprechen den lokal geprüften Dateien.
- Drei neue Odoo-Transaktionstests (übergeordneter Faktorwechsel und Rückwechsel, Referenzwechsel und Rückwechsel, Revisionsschutz und Kopie) sind registriert und Bestandteil der expliziten Community-Testauswahl. Diese Tests wurden hier nicht ausgeführt; Odoo fehlt im lokalen Container.
- Der aktuelle Freigabeschlüssel ist unverändert. Die Revisionsketten beider Mengeneinheiten und die Bestellrevision sind noch in einen neuen, versionierten Schlüssel zu übernehmen. Implizite Änderungen, native UoM-Berechnungen, gemeinsamer Lock aller Geltungsbereichsdatensätze einschließlich veränderbarer Referenzhierarchie, parallele Transaktionen und bestehende Datenbankupgrades bleiben offen. Keine Freigabeentscheidung darf auf dem ungesperrten Resolver basieren.
- Keine Bestell-/Versandübergänge geändert, keine historischen Bestellungen oder Lagerbewegungen bearbeitet. Kein Zugriff auf Produktivdaten, kein Merge nach main.

Nächstes Paket: versionierter vollständiger Freigabeschlüssel und Tests gegen Wiederverwendung alter Schlüssel; danach gemeinsame Sperrordnung und persistentes Genehmigungsmodell.
