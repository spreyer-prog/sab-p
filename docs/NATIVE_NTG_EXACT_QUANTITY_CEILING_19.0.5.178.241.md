# SAB-P 19.0.5.178.241 – Mengenobergrenzen der Nachtragsabrechnung

Ausgang: `ac3ff9b8e42da4a0a45c749a21aa9a754ca5ef31`, ausschließlich `agent/leitfaden-gesamtstand`. Modul .240 → .241.

## Nachweis und operative Änderung

Die bestehende native Buchungssperre übersprang positive Vertragsmengen, die auf die Mengeneinheit gerundet null ergeben. Außerdem konnte eine positive Rechnungs- oder Gutschriftmenge unter der UoM-Rundung die bisherige Mengenobergrenze umgehen (auch ohne Nettobetrag). Das betrifft neue Kundenbelege mit NTG-Prüfung, nicht eine nachgewiesene historische Fehlbuchung.

Der vorhandene Buchungspfad prüft die ungerundeten umgerechneten kumulierten Mengen bei Rechnungen und Gutschriften gegen die Vertrags- bzw. bereits netto fakturierte Menge. Nur numerisches relatives Rechenrauschen bis 1e-12 wird toleriert; keine kommerzielle UoM-Rundung für die Obergrenze. Positive sehr kleine Vertragsmengen bleiben im Mengen- und Wertvergleich; deren Mengenschluss wird ebenfalls ungerundet geprüft. Bei normalen Vertragsmengen bleibt die bisherige kaufmännische Schlussrechnungserkennung einschließlich UoM-Rundung bestehen. Währungsrundung, echte Abschläge, Nullmengen-Sperre und bisheriger Umgang mit negativen Vertragspositionen unverändert. Kein Eingriff in gebuchte Historien, keine neue Vertragsgrundlage.

## Tatsächlich ausgeführte Prüfungen

Ausgangs-SHA: GitHub Schnelltests [50755823860](https://github.com/spreyer-prog/sab-p/actions/runs/50755823860) und Community [50755823877](https://github.com/spreyer-prog/sab-p/actions/runs/50755823877), beide completed/success. Gelesene Joblogs: 1990 Python, 21 JS, 444 reguläre native Odoo-Tests (0 failed, 0 errors), 8 PostgreSQL-Tests, 4 unabhängige ORM-Szenarien, 2 Mindestbestandsprüfungen, Community-Matrix-GUI erfolgreich. Separate native Aggregationsdiagnosen weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1.

Lokal: 13 isolierte Tests der beiden tatsächlichen Methodenkörper mit synthetischen Testdoppeln für Mengen-/Werteingaben und Einheitenprüfung; Ausgang 8 Fehler, Kandidat 13/13 erfolgreich. Python-Syntax dieser Ausschnitte und des lokalen Prüfscripts erfolgreich; Übereinstimmung der lokal geprüften Ausschnitte mit dem Kandidaten mittels Länge und FNV-1a-Prüfsumme kontrolliert. Keine vollständige lokale Modulinstallation. Sechs zusätzliche reguläre Schnelltestmethoden verwenden die echten Helper aus der Moduldatei. Native Testmethode test_purchase_ntg_pending_blocks_native_final_post prüft zusätzlich synthetische Rechnungs- und Gutschriftentwürfe knapp oberhalb der Mengenobergrenze über die tatsächliche Buchungsaktion; die exakte Menge wird ausschließlich innerhalb einer zurückgerollten Testfixture gesetzt. Neue vollständige CI und Enterprise-Abnahme offen.

## Umgebung und Übergabe

GitHub-API verfügbar. Git-Checkout DNS-Fehler, kein lokales Odoo/PostgreSQL. Chromium 144.0.7559.96 tatsächlich gestartet; Navigation zum freigegebenen Entwicklungsbranch ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log verfügbar; Ausgangs-SHA ohne Commit-Status-Einträge. Offene PR 1 verweist auf den freigegebenen Branch; keine PR-Aktion. Parallele externe Arbeitsstände nicht vollständig überprüfbar; SHA-gebundene Kandidatenänderung, erwarteter Remote-HEAD vor Ref-Aktualisierung, keine Force-Aktualisierung. Kein produktiver Zugriff.

Dies ist eine operative Korrektur des bestehenden Buchungsschutzes, keine vollständige revisionsübergreifende Nachtragsabrechnung. Die Bestellaggregation bleibt das zentrale offene Paket. Der gelesene Singleton-Adapter in sab_purchase_material_allocation.py, native Bestellerzeugung in sab_odoo_purchase_bridge_runtime.py, Warenbewegungszuordnung in sab_odoo_stock_bridge.py und beidseitige Validierung in sab_native_purchase_material_validation.py müssen gemeinsam auf mehrere persistente Quellen je kommerzieller Bestellposition umgestellt und im nativen vollständigen Buchungsablauf nachgewiesen werden. Keine Abnahme.
