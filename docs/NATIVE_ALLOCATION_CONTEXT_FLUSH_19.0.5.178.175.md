# Native Materialzuordnung und Bestellentwurfsverschiebung – 19.0.5.178.175

Ausgang: `d2360060704260e1f1986c4073ac3e851d67fd12`, ausschließlich `agent/leitfaden-gesamtstand`.
Am 18.12.2026 meldete die tatsächliche Community-Integration
[50221598586](https://github.com/spreyer-prog/sab-p/actions/runs/50221598586)
0 Failures / 1 Error bei 407 Tests. Fehler:
`TestSabStandardPurchaseBridge.test_explicit_free_stock_extra_native_receipt_and_return`,
in `relocate_nonstock_draft_lines`: Beim Zusammenführen würden sich
Bestellkonditionen oder Materialzuordnungen ändern. Die konkrete abweichende
Spalte wird im Ausgangslog nicht ausgewiesen. Schnelltests
[50221598563](https://github.com/spreyer-prog/sab-p/actions/runs/50221598563)
waren erfolgreich.

Die neue Zuordnungs-Schreibschicht aus .174 besitzt einen eigenen flushenden
Savepoint. Odoo 19 führt globale Cursor-Flushes über die Default-Umgebung der
Transaktion aus, während recordset.flush_recordset() mit der Umgebung des
Recordsets rechnet. Die bestehende native Entwurfsverschiebung verwendet
skip_uom_conversion, damit geprüfte Preise, Texte und Liefertermine nicht
neu berechnet werden. Ein verzögerter Compute beim Savepoint-Flush kann
diesen Kontext verlieren. Das ist eine anhand des Quellcodes begründete
Fehlerhypothese, kein Nachweis der konkreten abweichenden Spalte.

Operative Korrektur: nach super().write(vals) die nativen Berechnungen
ausdrücklich im Recordset-Kontext abschließen, bevor die gespeicherte
Einzelzuordnung synchronisiert und der Savepoint verlassen wird. Die Sperren,
Mengen-/Identitätsprüfungen, Rückabwicklung und die bestehende strenge
Konditionsprüfung im Merge bleiben unverändert. Kein neuer Bypass.

Prüfung: sechs lokale isolierte Tests mit dem tatsächlichen Write-Methodenkörper
und synthetischem Modell des verzögerten Compute/Savepoint-Verhaltens.
Ausgang: 1 Failure / 1 Error; Kandidat: 6/6 PASS, Python-Syntaxprüfung der
lokalen Modell- und Testdatei PASS. Die bestehende native E2E-Regression
mit unterschiedlichen Bestelldaten und geprüftem Liefertermin bleibt erhalten
und prüft zusätzlich nach globalem Flush die Identität und unveränderte
ursprüngliche/aktuelle Menge und Einheit des Zuordnungssatzes.
Die neue native Integration muss die Korrektur noch bestätigen; die
isolierten Tests sind kein Odoo-/PostgreSQL-Nachweis.

Direkter Git-Zugang und Odoo.sh-HTTP scheitern in diesem Lauf an DNS,
Chromium vorhanden, Odoo.sh-Seite nicht geladen, keine authentifizierte
Sitzung/Build-ID/Enterprise-Logs, kein lokales Odoo. GitHub-API verfügbar.
Die beiden Projektaggregationsproben und die revisionsübergreifende Abrechnung
sind weiterhin offen; dieser Schritt behebt die durch .174 aufgetretene
Regression, schaltet noch keine Mehrfachaggregation frei.
Keine historische oder produktive Datenänderung, kein Merge/Force-Push.

Nächster Schritt: tatsächliche native Integration des Kandidaten auswerten,
dann die mengenbezogene Mehrfachzuordnung in Lager-/Retouren-/Mindestbestands-
und Rechnungsprozesse integrieren und die separaten 7→3-/2→1-Gates abschließen.
