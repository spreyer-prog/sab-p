# 19.0.5.178.213 – Native Kommissionierung: tatsächlicher Produktionslagerort

## Ausgang und reproduzierter Fehler

- Ausgangs-HEAD `e598537883c59e2d769811bf923fda5488febea9`, Version 19.0.5.178.212.
- Schnelltests [50538297549](https://github.com/spreyer-prog/sab-p/actions/runs/50538297549): success; Python-Log 1814 Tests OK, JavaScript 21/21.
- Community [50538297550](https://github.com/spreyer-prog/sab-p/actions/runs/50538297550): failure; Job 155940092299, **0 failed, 2 error(s) of 430 tests**. Beide neuen echten Regressionen `test_shared_full_commission_preserves_minimum_stock` und `test_shared_partial_commission_keeps_open_topup_once` scheitern in `_verified_native_commissions` an `ValueError: External ID not found in the system: stock.stock_location_production`.
- Die operative Odoo-19-Kommissionierung in `sab_odoo_stock_destination_fix.py` verwendet bereits einen passenden Produktionslagerort der Firma bzw. einen globalen Produktionslagerort. Der neue lesende Abgleich verwendete dagegen die alte XML-ID.

## Korrektur

Den tatsächlich gebuchten Ziellagerort des abgeschlossenen SAB-P-Pickings lesen, Leserecht prüfen und exakte Übereinstimmung mit dem Move, Nutzung production und Firmenzugehörigkeit prüfen. Kein Rückgriff auf heutige Stammdaten-Vorgaben, keine Erstellung von Lagerorten und keine historische Änderung. Die bisherigen Sperren für unbekannte Eigentümer, abweichende Lager, Einheiten, Folgebewegungen/Retouren und widersprüchliche Mengen bleiben unverändert. Zwei native End-to-End-Fälle bleiben unverändert aktiv, zusätzlich explizite Zielortassertionen.

## Nachweise / Grenzen

- Lokal isolierte Methodenkörperprüfung mit synthetischen Testdoppeln: 8/8 bestanden; Ausgangscode mit fehlender XML-ID: 3 Errors von 8. Neue Tests für firmeneigenen Zielort, abweichendes/fehlendes/falsches Ziel und Leserechte. Syntaxprüfung der lokalen Ausschnitte bestanden.
- Vollständige Kandidaten-CI und native Odoo-Regressionen erst nach Veröffentlichung nachweisbar.
- GitHub-API verfügbar; direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144.0.7559.96 gestartet; Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Sitzung, Build-ID oder Enterprise-Logs; keine lokale Odoo/PostgreSQL-Laufzeit. Kein Produktivzugriff, kein Merge/Force-Push.
- Native projektbezogene Mehrfachallokation (7→3 und 2→1), revisionsübergreifende Nachtragsabrechnung und vollständige Abnahme bleiben offen. Diese Fehlerkorrektur ist kein Aggregationsnachweis.
