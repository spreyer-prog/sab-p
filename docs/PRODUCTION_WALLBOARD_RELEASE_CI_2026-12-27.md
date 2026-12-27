# Produktionsmonitor: CI-Korrektur vom 27.12.2026

Ausgang: `7f8190dce71558c73896713c985f6c655e8a754d`, Modul `19.0.5.178.416`.

Die GitHub-Community-Integration [52132004911](https://github.com/spreyer-prog/sab-p/actions/runs/52132004911), Job 161200829674, meldet 0 failed, 1 error(s) of 607 tests. Der einzige Fehler betrifft `TestCabinetFirstBom.test_production_wallboard_selection`: Der synthetische Projektleiter besitzt keinen Lesezugriff auf `sale.order`, den die bestehende Auslieferungsfreigabe voraussetzt. Die Schnelltests 52132004888 waren erfolgreich.

Der Test prüft nun zunächst die berechtigte Ablehnung ohne Vertragsleserecht und den unveränderten Freigabezustand samt sichtbarem Verteiler. Danach erhält ausschließlich der synthetische Testbenutzer die bestehende Lagerrolle; mit ihr muss die Freigabe gelingen und der Verteiler aus dem aktiven Monitor verschwinden. Keine Änderung an Produktcode, ACL, Modellversion oder Bestands-/Buchungslogik. Kein genereller Zugriff auf Kundenaufträge für Projektleiter.

Abnahme: erneute native CI erforderlich. Lokaler Odoo-Lauf und authentifizierter Odoo.sh-Zugang in diesem Lauf nicht verfügbar (DNS/Browser-Navigation fehlgeschlagen). Keine Enterprise- oder GUI-Abnahme behauptet. Keine produktiven Daten verwendet.
