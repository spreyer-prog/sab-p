# 18.12.2026 – Empfangsstatus bei nicht eindeutiger Materialzuordnung

Ausgang a5dfb5534b76c0280cf70c15d847a45de70fa3fa, Version 19.0.5.178.172. Ausschließlich agent/leitfaden-gesamtstand. Abgegrenztes Teilpaket der Punkte 2/4/7, keine neue Zuordnungsarchitektur.

## Tatsächlicher Ausgangsnachweis

- Schnelltests [50206247986](https://github.com/spreyer-prog/sab-p/actions/runs/50206247986) success, gelesener Python-Job 154839327314: 1566 Tests OK; JavaScript-Job 154839327633 success.
- Community [50206248047](https://github.com/spreyer-prog/sab-p/actions/runs/50206248047) success, gelesener Job 154839327989: 404 native Tests ohne Fehler, 5 PostgreSQL-Tests, zwei Mindestbestandsproben PASS. Beide separaten Aggregationsproben bleiben KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.
- Live-Matrix-GUI PASS einschließlich Technikfreigabe, UV3-Übergabe, Einkaufsbearbeitung ohne zweite Technikfreigabe und persistierter Lieferantenzuordnung (UV3 Menge 10, Angebots-/Technik-/aktueller EK 60/90/80).
- Kein ci/odoo.sh-Status. Kein direktes Git (DNS), kein lokales Odoo/PostgreSQL. Chromium 144 tatsächlich gestartet, Navigation zur vorgegebenen Entwicklungs-Buildseite ERR_BLOCKED_BY_ADMINISTRATOR; zusätzlich fehlende DNS-Auflösung. Kein authentifizierter Browser/Build/Enterprise-Logs. PR #1 verweist auf Ausgangs-SHA; nicht gemergt. Keine laufenden GitHub Actions zum Prüfzeitpunkt und kein lokal vorhandener Checkout. Parallele Entwicklungsautomation laut Benutzer gestoppt; andere unpublizierte Arbeitsstände nicht verifizierbar.

## Operative Änderung

Die vorhandene abschließende Bedarfsberechnung in sab_odoo_stock_bridge nutzt _native_requirement_display_receipt_status. Die Mengenanzeige und der Projektfortschritt prüften bereits die Stücklistenherkunft und beidseitige native Materialidentität; der einzelne Bedarfsstatus tat das noch nicht. Bei einem zusätzlichen Rücklink bzw. fremder Stücklistenherkunft konnte daher trotz Mengenprüfungswarnung ein scheinbar gültiger Teil-/Vollwareneingang angezeigt werden.

Der Statuspfad ruft vor der bestehenden ungerundeten Empfangshistorie dieselben vorhandenen lesenden Prüfungen auf. Bei ValidationError konservativer bestehender Status ordered statt partial_received/received, separate Mengenprüfungswarnung bleibt erhalten. Keine Zugriffsrechte erweitert; Berechtigungsfehler werden nicht pauschal verschluckt. Keine Mengen, Reservierungen, historischen Links, Lagerbewegungen oder Preise ändern. Kein automatischer Reparaturversuch.

## Prüfungen

8 lokale isolierte Tests mit nachgebildeten ORM-Objekten, tatsächlichen Methodenkörpern aus dem Ausgangsstand sowie simuliertem Historienresolver: Ausgang 6 Fehler, Kandidat 8/8 bestanden. Fünf ungültige Zuordnungs-/Herkunftsfälle und eine Zugriffsgrenze reproduziert; korrekte Teil-/Voll-/Nullmengen und bestehender Historienfehler-Fallback bleiben erhalten. Syntaxprüfung der lokalen Ausschnitte und des neuen nativen Testausschnitts bestanden. Keine lokale Odoo-Ausführung.

Ergänzte native Regression im bestehenden UoM-Bridge-Test: echte Teil- und Restlieferung 2+4, zusätzlicher synthetischer Rücklink nur innerhalb der frischen Testdaten, korrekter konservativer Status und separate Warnung bei unverändertem Lagerzugang und Projektreservierung, nach Rücknahme des Testfehlers wieder gültige Mengen und Status. Keine automatischen Rechnungen, eingefrorene Angebots-/Technikreferenzen prüfen. Neue native CI und Enterprise/GUI noch nicht ausgeführt bzw. nicht nachgewiesen.

## Offen

Zentrale projektbezogene und projektübergreifende Bestellaggregation bleiben offen. Die vorhandenen Modelle erzwingen weiterhin Ein-Bedarf-Zuordnungen; ein Teilumbau nur in der Zeilenerzeugung wäre nicht buchungssicher. Nächster operativer Schwerpunkt muss die persistente mengenbezogene Mehrfachallokation mit gleichzeitiger Umstellung von Bestell-, Lager-, Retouren-, Mindestbestands- und Rechnungszuordnung sein. Dieser Patch ist weder Aggregation noch vollständige Abnahme. Revisionsübergreifende Abrechnung und Enterprise-Gesamtabnahme bleiben offen.
