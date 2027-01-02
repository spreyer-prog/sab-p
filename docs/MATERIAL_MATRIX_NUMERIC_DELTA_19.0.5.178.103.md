# Materialmatrix: eindeutige EK-Abweichungen in Browser und Excel

14.12.2026, Ausgangs-HEAD `b0fc86d28c576cd38c2f14d8b1623264b882201f`. Nur Entwicklungsbranch `agent/leitfaden-gesamtstand`.

## Befund und Korrektur

Die Prozentabweichungen der drei operativen Materialmatrix-Tabellen wurden bisher ohne Vorzeichenfarbe gerendert. Die Excel-Ausgabe nutzte einfache Zellvergleiche >0 und <0 auch über Textwerte; fehlende Referenzen sind jedoch keine Kostenabweichungen. Die gemeinsame Prozentdarstellung färbt positive Werte rot und negative grün, unbekannte/fehlende Referenzen und auf null gerundete Prozentwerte bleiben neutral. In allen drei exportierten Tabellen verwenden die Abweichungsspalten fest vorgegebene bedingte Formatierungen mit ISNUMBER, relative Zeile und festem Spaltenbezug. Die Zellwerte bleiben unverändert; keine aus Benutzerdaten erzeugten Formeln, keine neue Kalkulationslogik, keine Änderung von EK-Snapshots, Materialmengen, Rollen oder Historien.

## Nachweise und Grenzen

Ausgangs-CI: Schnelltests 49390276947 und Community 49390276924 success; gelesener Python-Job 152012298472: 1171 Tests, davon 6 übersprungen; Community-Job 152012298396: 365 reguläre native Tests, 5 PostgreSQL-Prüfungen und 2 Mindestbestandsprüfungen erfolgreich. Separate native Aggregationsdiagnose: E2E-Marker für Wareneingang/Retoure/Wiederherstellung/Rechnung vorhanden, anschließend weiterhin 7 statt 3 native Zeilen. Kein Odoo.sh-Commitstatus.

Lokal: Python-Syntax eines isolierten Kandidatenharnesses und zwei Testmethoden (acht Prozentfälle und echter XLSX-Export mit fünf verschiedenen Zellwerten, Prüfung der gespeicherten bedingten Regeln und neutraler Texte) erfolgreich; kein vollständiger Checkout, kein lokaler Odoo-Lauf, keine Excel-Rendering-Engine. Isolierte Export-/Prozentregressionen sowie zwei bestehende native Matrixmethoden erweitert; Kandidaten-CI noch gesondert nachzuweisen. Chromium lokal gestartet, Navigation zum vorgegebenen Odoo.sh-Einstieg ERR_BLOCKED_BY_ADMINISTRATOR; DNS für github.com und www.odoo.sh fehlgeschlagen. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Logs verifiziert. GitHub-API verfügbar. Keine historischen oder produktiven Daten verändert.

Dieses Paket ist eine begrenzte operative Darstellungs-/Exportkorrektur zu Punkt 7, keine vollständige Matrixabnahme und keine Mehrfachaggregation. Die native Bestellerzeugung verwendet weiterhin eine Einzelzuordnung pro purchase.order.line; die durchgängige Mehrfachallokation einschließlich Empfangs-, Retouren- und Rechnungszuordnung bleibt offen.
