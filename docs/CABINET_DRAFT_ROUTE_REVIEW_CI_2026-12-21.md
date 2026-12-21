# Lieferentwurf: Schnelltest-Fixture an aktuelle Routenprüfung angepasst – 21.12.2026

Ausgang: `5cf819d2845c5fe9240d2e529bb09a113336d194`, Modul 19.0.5.178.246, ausschließlich agent/leitfaden-gesamtstand.

## Befund und Korrektur

Der Schnelltestlauf [50852079096](https://github.com/spreyer-prog/sab-p/actions/runs/50852079096) meldet bei 2061 Tests sieben Errors in ExistingDraftReview (AttributeError: int has no attribute with_company). Die ältere Fixture modellierte die Lieferadresse als Integer, enthielt weder die native Route noch die inzwischen geprüften Stücklisten-/Bewegungsfelder und lud die neue Routenprüffunktion nicht. Die Fixture bildet jetzt eine direkte gültige Auslieferungsroute ab und kompiliert den tatsächlichen vorhandenen Routenhelper zusammen mit dem Review-Methodenkörper. Die neun bisherigen Assertions bleiben erhalten; keine Änderung der Geschäftslogik, kein Abschwächen der Sperren.

Lokaler isolierter Test der aus dem Repository übernommenen Klasse und der zwei tatsächlichen Modellmethoden: vor Änderung sieben Errors in neun Tests, nach Änderung neun von neun erfolgreich; Python-Syntax erfolgreich. Kein vollständiger lokaler Checkout oder Odoo-Runtime. Vollständiger neuer Schnelltestlauf ist gesondert nachzuweisen. Modulversion unverändert.

## Tatsächlicher Ausgangsnachweis

[Community 50852079077](https://github.com/spreyer-prog/sab-p/actions/runs/50852079077): completed/success, gelesen: 0 failed, 0 errors of 444 Tests, 8 PostgreSQL-Tests, vier reale ORM-Parallelfälle, beide Mindestbestandsproben PASS, Materialmatrix-GUI inklusive Lieferantenauswahl, Mengenänderung, Technikfreigabe, Ersatz, Entfernung und Ergänzung PASS. Drei gesonderte Aggregationsproben bleiben negativ: 7 statt 3, 2 statt 1, gemischte Projekt-/Lagermenge 2 statt 1. Keine fachliche Aggregationsabnahme.

Chromium 144 tatsächlich gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR; Git-DNS ebenfalls fehlgeschlagen. Kein authentifizierter Odoo.sh-Zugang, keine aktuelle Build-ID, keine install.log/odoo.log; kombinierter Commitstatus leer. Externe Arbeitsverzeichnisse nicht einsehbar. Keine produktiven Daten, historischen Buchungen, Änderungen an main oder zusätzlicher Entwicklungsauftrag.

Der operative Aggregationsumbau ist weiterhin offen. Der aktuelle Adapter in sab_purchase_material_allocation.py erzwingt explizit eine Singleton-Zuordnung je Bestellposition; die Bestellerzeugung, Lagerbewegungen und Gegenprüfungen müssen gemeinsam umgestellt werden. Diese CI-Korrektur ist kein Ersatz dafür.
