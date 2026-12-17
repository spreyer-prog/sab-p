# Live-Materialmatrix: verschachtelte Lieferantenauswahl – 17.12.2026

Ausgang: `88104d1d367169661460a6600b12925a42bd78e4`, Modul `19.0.5.178.161`, ausschließlich Entwicklungsbranch `agent/leitfaden-gesamtstand`.

## Tatsächlich gelesener Ausgangs-CI

- [Schnelltests 50028164965](https://github.com/spreyer-prog/sab-p/actions/runs/50028164965): completed/success, Python 1504 Tests OK, JavaScript success.
- [Community 50028164979](https://github.com/spreyer-prog/sab-p/actions/runs/50028164979): completed/failure. Regulär 397 Odoo-Tests ohne Failures/Errors, beide Mindestbestandsproben PASS. Native Bestellaggregation bleibt KNOWN_FAIL: 7 statt 3 sowie 2 statt 1.
- Live-Mengenänderung, technische Freigabe und UV3-Übergabe an Einkauf PASS. Die Einkaufsmaske, sichtbare Matrix und Lieferantendialog wurden erreicht. Der Abbruch erfolgte bei `supplier.get_by_role('button', name='Abbrechen', exact=True).click()` mit Playwright-Timeout 30 s. Kein Nachweis der Einkaufs-Mengenänderung.
- Quellcodeprüfung: Die aktive SAB-P-Zuordnungsmaske startet automatisch ein natives, verschachteltes SelectCreateDialog. [Odoo 19 SelectCreateDialog XML](https://github.com/odoo/odoo/blob/19.0/addons/web/static/src/views/view_dialogs/select_create_dialog.xml) verwendet dafür `o_select_create_dialog_content` und `o_form_button_cancel` (Close), während [ViewButton](https://github.com/odoo/odoo/blob/19.0/addons/web/static/src/views/view_button/view_button.xml) die separate Form-Abbruchaktion mit `special="cancel"` rendert. Die bisherige dynamische .last-Auswahl unterscheidet beide nicht. Ob die automatische Auswahl im Ausgangslauf tatsächlich vollständig geöffnet war, ist allein aus dem Timeout nicht bewiesen; der neue Test verlangt dies ausdrücklich.

## Änderung

Nur Testinfrastruktur und Dokumentation; keine Modulversionserhöhung, kein neuer Bestell-/Lagerpfad. Der bestehende reale Browserlauf erhält einen synthetischen Lieferanten ohne Materialzuordnung. Er muss jetzt den automatisch geöffneten nativen Auswahldialog mit Artikelbezug nachweisen, ihn schließen, die unveränderte Zuordnungszeile sehen, ihn bewusst erneut öffnen, den synthetischen Lieferanten auswählen, die Auswahl in der richtigen Zeile sehen und den übergeordneten Dialog verwerfen. Vorher/Nachher-Vergleich der persistenten Mengen, Lieferantenartikel und EK der betroffenen Original-/Paketzeile. Anschließend unverändert die eigentliche Einkaufsbearbeitung mit Angebots-/Technikreferenz ausführen. Kein übersprungener Prüfpunkt und keine automatische Übernahme.

Lokaler Kandidat: Python-Syntax des neuen Helfers und der isolierten Testdatei bestanden; 1 echter Chromium-Test auf synthetischem HTML bestanden (alter .last/Abbrechen-Locator findet keinen passenden Button, neuer Pfad schließt beide Dialoge korrekt). Dieser DOM-Test ist keine Odoo- oder Rollenabnahme. Vollständiger lokaler Checkout, Odoo/PostgreSQL nicht verfügbar; tatsächlicher Git-Zugriff über Connector, direkter Git- und Odoo.sh-DNS fehlgeschlagen. Chromium 144 steuerbar, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; keine authentifizierte Sitzung oder Enterprise-Logs. Offener PR #1 unangetastet.

Kandidaten-CI muss gesondert geprüft werden. Keine historische oder produktive Datenänderung. Native Aggregation und revisionsübergreifende Abrechnung nicht umgesetzt; keine vollständige Abnahme.
