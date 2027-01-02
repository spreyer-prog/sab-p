# Materialmatrix: native Client-Aktionsstruktur – 17.12.2026

Ausgang 2286c24dabe7db4dc488d86e817905df2c473d21, Modul 19.0.5.178.157, ausschließlich agent/leitfaden-gesamtstand.
Schnelltests 49996603383 success (1496 Python, JS-Job success); Community 49996603156 failure,
Job 154112685112: 396 reguläre native Tests ohne Fehler, Live-Mengenprüfung bestanden.
Nach Klick des direkten UV3-Freigabelinks fehlt das sichtbare Feld calculated_ek.
Separate native Aggregationsdiagnosen weiterhin 7 statt 3 und 2 statt 1.

Quellcodebefund: material_matrix_field.js ruft Aktionen per orm.call und direkt doAction
auf. Die zurückgelieferte _window-Aktion enthielt view_mode, aber kein views.
Odoo 19 action_service.js _loadAction gibt direkt übergebene Objekte unverändert zurück;
_preprocessAction ruft anschließend action.views.map auf. Das ist ein deterministischer
Vertragsfehler des bisherigen Aktionsobjekts (kein separat nachgewiesener Browser-Stacktrace
der konkreten Sitzung). Siehe https://www.odoo.com/documentation/19.0/developer/reference/backend/actions.html
und https://github.com/odoo/odoo/blob/19.0/addons/web/static/src/webclient/actions/action_service.js.

Korrektur: explizite vorhandene Formular-IDs in technischen und kaufmännischen
Kostenprüfungen, gruppenweiter und verteilerspezifischer Einkaufsbearbeitung und
unmittelbarer Lieferantenzuordnung. Kein neuer Wizard, keine geänderten Berechtigungen,
Preise, Freigabe- oder Buchungsregeln. Bestehende native Matrix-Regressionen prüfen
zusätzlich die tatsächliche view-Sequenz; GUI-Prüfung unverändert und weiterhin zwingend.

Lokal 4 isolierte Testmethoden an rekonstruierten exakten Kandidatenfragmenten
und deren JSON-Aktionsvertrag erfolgreich; Syntax dieser Fragmente geprüft.
Kein vollständiger lokaler Checkout, kein Docker/Odoo. Neue GitHub-CI und GUI-Freigabe
sind noch nachzuweisen. Chromium 144 lokal steuerbar, Navigation zur gewünschten Odoo.sh-URL
ERR_BLOCKED_BY_ADMINISTRATOR; DNS ebenfalls nicht verfügbar. Kein authentifizierter
Odoo.sh-Zugang, keine aktuelle Build-ID, keine install.log/odoo.log. GitHub-API verfügbar,
Commit-Baum isoliert auf Ausgangs-SHA vorbereitet, PR #1 nicht verändert.
Keine historischen Daten, keine Produktivdaten, kein Merge/Force-Push.

Operative Mehrfachallokation/Bestellaggregation und revisionsübergreifende Abrechnung bleiben
offen. Keine Gesamtfreigabe.
