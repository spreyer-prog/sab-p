# Manuelle NTG-Kalkulation: Preis- und Materialstand – 19.0.5.178.193

19.12.2026, ausschließlich `agent/leitfaden-gesamtstand`.
Ausgangs-HEAD `9aa1af64908d94fbabb3d5e2c0e2e8e6060548a9` (19.0.5.178.192).

## Tatsächlicher Ausgangsnachweis

Schnelltests [50405545459](https://github.com/spreyer-prog/sab-p/actions/runs/50405545459) und Community [50405545472](https://github.com/spreyer-prog/sab-p/actions/runs/50405545472) completed/success.
Gelesene Logs: 1.656 isolierte Python-Tests, 420 native Odoo-Tests ohne Fehler,
8 PostgreSQL-Paralleltests, vier konkurrierende ORM-Sitzungsszenarien,
beide Mindestbestandsproben PASS, Materialmatrix-GUI und Lieferantenzuordnung PASS.
Die separate native 7→3-Diagnose und projektübergreifende 2→1-Diagnose sind
weiterhin ausdrücklich KNOWN_FAIL, keine fachliche Abnahme.

## Operatives Paket

Die manuelle Einkaufs-Nachtragskalkulation band ihren Dialog bisher an den
Materialstand, aber nicht an die zur Anzeige verwendeten Angebotsfaktoren.
Auch bei geändertem Materialstand konnte die Preisvorschau neu berechnet
werden, obwohl die Übernahme denselben Dialog wegen veralteter Quelle sperrte.
Jetzt wird bei Dialoganlage zusätzlich ein serverseitiger Snapshot der
Revisions-, Währungs- und tatsächlichen Preisfaktoren gespeichert. Die
Vorschau prüft den Materialstand und die Preisfaktoren. Bei Abweichung
wird der Preis nicht angezeigt und der Übernahmebutton ausgeblendet;
eine konkrete Meldung verlangt erneutes Öffnen. Direkter RPC kann
diese Sperre nicht umgehen: unter dem bestehenden Savepoint und der
Angebots-/Material-Sperre werden die Faktoren vor Stammdatenanlage geprüft.
Die übliche Arbeitszeitbearbeitung im Dialog bleibt möglich. Bestehende
Rollen und der Preisvergleich nach tatsächlicher Übernahme bleiben
unverändert. Kein Eingriff in Originalangebote, Bestell- oder Lagerhistorie.
Alte offene transiente Dialoge ohne Snapshot müssen neu geöffnet werden.

## Prüfung und Grenzen

Sechs lokale isolierte Tests des rekonstruierten Snapshot-Helfers erfolgreich:
JSON-Roundtrip, jede einzelne Preisfaktoränderung, Revisions- und
Währungsidentität, Währungsrundung und fehlender Altdialog-Snapshot.
Weitere sechs isolierte Prüfungen des rekonstruierten Vorschau-Methodenkörpers
mit Testdoppeln (gültige Vorschau, Preis-/Materialdrift, fehlende Berechtigung,
Duplikat und unbestätigte Zeit) erfolgreich, Syntaxprüfung beider lokalen
Testdateien bestanden. Bestehende isolierte Regression und native manuelle Nachtragsregression
erweitert (Faktor 1,2 → 1,3; veralteter Dialog ohne Preis und gesperrt,
kein Kalkulationsartikel, neu geöffneter Dialog mit geändertem Preis;
Rückkehr zur Ausgangsbasis). Neue vollständige CI und native/GUI-Abnahme
nicht vor Veröffentlichung nachgewiesen. Kein lokaler vollständiger
Git-Checkout oder Odoo-/PostgreSQL-Laufzeit.

GitHub-API verfügbar; direkter Git- und Odoo.sh-DNS fehlgeschlagen,
Chromium 144 tatsächlich gestartet, Navigation ERR_BLOCKED_BY_ADMINISTRATOR.
Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder Enterprise-Logs.
Offener PR unberührt. Keine Änderung an main, kein Merge/Force-Push,
keine Produktivdaten. Die zentrale native Mehrfachallokation (7→3,
2→1) und revisionsübergreifende Abrechnungsgrundlage bleiben offen.
Dieses Paket ändert weder native Bestellpositionszahlen noch Abrechnung.
