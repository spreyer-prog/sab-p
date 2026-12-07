# Artikel-Ampel im Materialworkflow – 19.0.5.120.0

Stand 07.12.2026. Ausgangspunkt: `30b7000bba9287e4a714cdb8221d348e1ce9010c` (19.0.5.119.0), ausschließlich Entwicklungsbranch `agent/leitfaden-gesamtstand`.

## Umfang

Die vorhandene Artikel-Ampel war in der Bedarfsdetailansicht, der nativen Bestellung und dem Einkaufs-Materialänderungsdialog sichtbar. Die neue gruppierte Einkaufsübersicht (eigenständige Liste und eingebettete Liste), die technische Stücklistenposition und der Lieferantendialog zeigten sie jedoch nicht. Alle vier Stellen zeigen nun die aktuelle Ampel als schreibgeschütztes Badge und die Höchstmenge bei Gelb. Die Daten stammen aus dem aktuellen Odoo-Produktstamm, nicht aus einer kopierten Historie; beim Altprodukt wird dessen vorhandene native Produktverknüpfung verwendet. Fehlt diese, wird keine grüne Freigabe behauptet. Keine Änderung der Angebots-/Technik-Snapshots, Bestellmengen, Reservierungen, Freigaben oder bestehenden Buchungen. Der Einkauf behält seine eigenständige Materialbearbeitung.

## Separate verbindliche Artikel-Freigabe: verbleibender Umfang

Die vorhandene allgemeine Bestellfreigabe in `sab_odoo_purchase_approval.py` unterscheidet die Artikelampel nicht. Die Rollen Einkaufsleitung und Geschäftsführung sind bereits angelegt. Die neue Anzeige darf nicht als serverseitiger Ampel-Workflow ausgegeben werden. Vor dessen Implementierung sind insbesondere folgende Fälle als echte Odoo-Tests abzusichern:

| Fall | Verbindliches Soll |
| --- | --- |
| Grün | keine separate Artikelgenehmigung |
| Gelb bis exakt Grenzwert | keine separate Artikelgenehmigung |
| Gelb über Grenzwert | Pflichtbegründung und Entscheidung Einkaufsleitung oder Geschäftsführung |
| Rot, positive Bestellmenge | Pflichtbegründung, Entscheidung Geschäftsführung, Information Einkaufsleitung |
| Ablehnung / Änderung der Menge, Einheit, des Artikels oder der Ampelregel | keine Wiederverwendung einer unpassenden Freigabe; neue passende Entscheidung |
| Direkte Freigabe, Sammelbestellung, Versand, Ausdruck und RPC/ORM-Pfad | dieselbe serverseitige Prüfung; allgemeine Bestellfreigabe ersetzt keine Artikelgenehmigung |
| Historische Bestellung, Storno, Retoure | bestehende Freigaben/Buchungen nicht rückwirkend umschreiben |
| Fremdes Unternehmen / fehlender Produktbezug | keine Freigabe aus fremdem Unternehmen oder angenommene grüne Ampel |

Gelbe Höchstmenge fachlich je Bestellposition; vor einer Mengenprüfung müssen Bestell- und Stammdateneinheit konsistent sein. Keine ungefragte projektübergreifende Mengenaggregation der gelben Grenze. Die allgemeine Bestellfreigabe bleibt zusätzlich bestehen. Ein bereits vorhandener Entwurf darf erst mit einer passenden Artikel-Freigabe in die verbindliche Bestellung oder den Lieferantenversand übergehen. Keine pauschale zweite technische Freigabe.

## Prüfung und Koordination

Die isolierte neue Testdatei prüft Felddefinitionen, Ladefolge und alle vier XML-Stellen. Die beiden Python-Quellcodeprüfungen und Python-Kompilierung wurden lokal ausgeführt; die vollständigen XML- und übrigen Schnelltests sind im GitHub-Actions-Lauf des Paketcommits zu überprüfen. Der Ausgangscommit hat grüne GitHub-Schnelltests, jedoch keinen gemeldeten Odoo.sh-Commitstatus. Die bisherige Logdatei zu Build 43465180 gehört zum älteren Fehlerstand. Keine echte Odoo-Registry-/Browser-/Upgradeprüfung für dieses Paket. Keine lokale GitHub-Git-Verbindung; der Paketcommit wird aus dem SHA-fixierten GitHub-Dateistand aufgebaut und nur mit geprüftem Ausgangs-HEAD veröffentlicht.

Das parallel vorbereitete Mindestbestandspaket bleibt getrennt. Es wird hier weder in die Buchungs- oder Bestelllogik eingegriffen noch eine Freigabe erteilt. Nächster Schritt: tatsächlichen Odoo.sh-Build zuordnen und den getrennten verbindlichen Ampel-Workflow mit Transaktionstests implementieren.
