# Native Bestellentwurfszusammenführung: Kopfkonditionen und Dokumentstruktur – 19.0.5.178.234

20.12.2026. Ausgang 2ed0be3f7ef23f2757193fff893d043677f94f31, ausschließlich agent/leitfaden-gesamtstand.

## Ausgangsnachweis

- [Schnelltests 50684328026](https://github.com/spreyer-prog/sab-p/actions/runs/50684328026) und [Community 50684328010](https://github.com/spreyer-prog/sab-p/actions/runs/50684328010) abgeschlossen/success. Gelesene tatsächliche Joblogs: 1950 Python-Tests im erfolgreichen Lauf, JavaScript-Job success, 438 reguläre native Odoo-Tests (0 failed, 0 errors), 8 PostgreSQL-Tests, vier unabhängige reale ORM-Parallelszenarien, beide Mindestbestandsproben PASS.
- Die tatsächliche Matrix-GUI einschließlich Sammelergänzung und Live-Kostenvorschau der Version .233 ist erfolgreich abgeschlossen; UV1=110, UV2=26, UV3=80, Angebotsbasis=180, aktuell=216, UV3 Technik-EK=90. Das korrigiert den roten Browsernachweis aus .232.
- Beide separaten nativen Aggregationsproben weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Reguläre CI-Erfolge sind keine vollständige Abnahme.

## Operative Änderung

Die vorhandene lieferantenbezogene Zusammenführung unversendeter Entwürfe gruppierte nur nach einer Teilmenge der Bestellkopfkonditionen. Ein abweichender Einkäufer, eine andere Dringlichkeit oder andere Liefererinnerungseinstellungen konnten durch das Verschieben der Zeilen und die Stornierung des Quellentwurfs stillschweigend verloren gehen. Odoo 19 führt diese als native Kopffelder (siehe https://raw.githubusercontent.com/odoo/odoo/19.0/addons/purchase/models/purchase_order.py). Außerdem sind Positionssequenzen dokumentlokal: ein einfaches Verschieben in einen anderen Entwurf kann die Zuordnung von Abschnitts-/Unterabschnitts- und Notizzeilen zu Produkten verändern.

Die operative Gruppierung berücksichtigt zusätzlich Einkäufer, Priorität, Erinnerung aktiv und Vorlauftage. Dokumente mit beliebigen Anzeige-/Textzeilen erhalten eine eigene Gruppierungsidentität und werden unverändert separat weitergereicht. Normale kompatible Entwürfe werden weiterhin zusammengeführt und der vorhandene Gesamtbetrags-/Historienabgleich bleibt in Kraft. Bewusst konservativ: auch unterschiedliche Einkäufer oder deaktivierte Erinnerung mit unterschiedlichen Vorlauftagen führen zu getrennten Entwürfen; strukturierte Dokumente werden nicht automatisch neu sortiert. Der bestehende Umgang mit unterschiedlichen RFQ-Erstell-/Fristdaten bleibt unverändert. Keine Änderung der Berechtigungen, der persistenten Bedarfsidentitäten oder historischer Buchungen. Kein Versand.

## Tests

Fünf lokale isolierte Tests mit synthetischen Testdoppeln gegen die tatsächlichen zwei Gruppierungshelfer: Ausgang 8 fehlgeschlagene Assertions/Subtests, Kandidat 5/5 bestanden. Positivfälle für gleiche Kopfkonditionen und selektive Gruppierung bei gemischter Auswahl; Negativfälle für vier unterschiedliche Kopfwerte sowie Abschnitt, Unterabschnitt und Notiz. Syntax der lokal geprüften beiden Methoden, der neuen Testdatei und des neuen nativen Testfragments bestanden. Die vorhandene isolierte Preflight-Fixture wurde um das leere order_line-Feld ergänzt. Die bestehende native Regression test_explicit_merge_normalizes_existing_free_stock_draft_groups wurde erweitert: tatsächliche getrennte native Entwürfe bei Prioritäts-/Erinnerungsunterschieden und Abschnittszeile, unveränderte Bedarfs-/Allokationsidentität, danach unveränderte bisherige positive Zusammenführung und Wareneingang. Vollständige Kandidaten-CI und Odoo.sh/GUI noch nicht nachgewiesen. Keine Behauptung einer lokal ausgeführten nativen Regression.

## Arbeitsumgebung und Abnahmegrenzen

GitHub-API verfügbar; direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen. Chromium 144.0.7559.96 tatsächlich gestartet, Branch-Navigation ERR_BLOCKED_BY_ADMINISTRATOR. Keine authentifizierte Odoo.sh-Sitzung, Build-ID oder install.log/odoo.log verfügbar. Kein lokales Odoo/PostgreSQL. Offener PR #1 auf dem Entwicklungsbranch, kein Merge. Isolierter Arbeitsstand auf dem gelesenen SHA, erwarteter Remote-HEAD vor Veröffentlichung zu prüfen. Keine Produktivdaten, keine zusätzliche Automation.

Die zentrale Projektbestellaggregation bleibt ungelöst. Aktive 1:1-Zuordnungsprüfung in sab_purchase_material_allocation.py, gegenseitige Links in sab_native_purchase_material_validation.py, native Bestellerzeugung und Mindestbestandsplanung wurden geprüft. Ein Zusammenlegen ohne gemeinsam umgestellte persistente Mehrfachallokationen, Bedarfsbilanz, native Bewegungsherkunft und Retouren-/Rechnungsadapter würde die Konsistenz gefährden. Dieses Paket ist ein operativer Korrekturschritt der bereits vorhandenen Entwurfszusammenführung, kein Nachweis der Projektmehrfachaggregation. Nächster größerer Schritt: gemeinsame operative Mehrfachallokation einschließlich Stock- und Bedarfsadapter, anschließend native 7→3-/2→1-Regressionen. Revisionsübergreifende Abrechnung und Enterprise-Gesamtabnahme bleiben offen.
