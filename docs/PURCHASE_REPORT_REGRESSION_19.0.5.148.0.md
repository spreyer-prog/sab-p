# Report-Regression und Community-CI-Korrektur – 19.0.5.148.0

Ausgangspunkt: `58209eb9fc2070c78cf4881e5ca619d1e484aa9f`. Am 08.12.2026 UTC: [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48182224674) erfolgreich; [Odoo 19 Community](https://github.com/spreyer-prog/sab-p/actions/runs/48182224629) **0 failures, 1 error of 167 tests**. Kein Odoo.sh-Commitstatus.

## Ursache und Korrektur

Der bestehende Test `test_composer_rechecks_after_open_and_rejects_mass_mail` legte einen Composer an und setzte unmittelbar danach den Artikel auf Rot. Die verzögerte Berechnung der Template-Anlagen war noch ausstehend. Beim Eintritt in `assertRaises` flushte Odoo die Umgebung und rief bereits den neuen PDF-Reportschutz auf. Dieser blockierte wie vorgesehen, aber außerhalb des erwarteten Ausnahmebereichs. Der Test erreichte somit nicht die beiden vorgesehenen Composer-Sendepfade.

Der Test schließt die erste Dialogphase mit `env.flush_all()` ab, solange der Artikel noch Grün ist. Danach erfolgt die Rot-Änderung; beide ursprünglichen Ausnahmeprüfungen bleiben unverändert. Kein Bypass, keine Unterdrückung von Ausnahmen und keine Lockerung der Report- oder Versandfreigabe. Die Korrektur ist erst mit grünem Community-Lauf bestätigt.

Zwei zusätzliche Odoo-Regressionen in der bereits verpflichtend ausgewählten Klasse prüfen beide nativen Reportnamen für PDF/HTML/Text bei fehlender Rot-Freigabe sowie die Nichtanwendung der Ampelprüfung auf gewöhnliche und bereits bestätigte Bestellungen (nur Guard, kein tatsächliches Rendering im zweiten Fall).

## Nachweisgrenze

Lokale Syntaxprüfung der drei geänderten/neuen Testmethoden erfolgreich. Kein lokaler Odoo-/PostgreSQL-Test. Der Community-Workflow ermittelt alle Methoden der Klasse automatisch. Neuer CI-Lauf noch offen. Keine HTTP-, SMTP-, Replica-, Enterprise- oder Paralleltransaktionsabnahme. Keine Änderung der operativen Modell-/Controllerlogik, Bestellungen, Angebotsbasis oder Produktivdaten; lediglich Tests, Dokumentation und Modulversion.

Nächster Schritt: Community-Lauf vollständig auswerten; erst bei grünem Stand die Mailwarteschlange und die Aktualität der versandten Anlagen weiter absichern.
