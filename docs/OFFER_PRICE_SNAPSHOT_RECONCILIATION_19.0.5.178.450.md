# Materialpreiswarnung: eingefrorene EK-Basis abgleichen – 19.0.5.178.450

Ausgang: 78e423e22a9c8805fc9c5f118f37ce7e23886a07, ausschließlich agent/leitfaden-gesamtstand. Ausgangs-CI 52384149380 und 52384149359 success; direkt gelesener Job 162031975870: 629 native Tests, 0 failed/0 errors, vier vorhandene Preiswarnungs-Tests gestartet; alle drei Aggregationsproben, beide Mindestbestandsproben und Community-Matrix-GUI PASS.

Die vorhandene Preiswarnung im Angebotskopf konnte bei einer nur teilweise vorhandenen Komponentenliste deren aktuellen EK mit dem vollständigen historischen EK vergleichen. Dadurch konnten vermeintliche Preissenkungen und unzutreffende Nachlassempfehlungen entstehen.

Die tatsächliche Vergleichsmethode prüft jetzt zunächst die gerundete Summe der eingefrorenen normalen Pflichtkomponenten plus eingefrorene Platzhalter gegen den gespeicherten Material-EK. Fehlende, überschüssige oder ungültige Kostennachweise führen zur vorhandenen Warnung ohne Gesamtempfehlung; keine historische Preis- oder Komponentenänderung, kein Datenupgrade. Vollständig prüfbare Positionen werden weiterhin verglichen. Hilfsmaterial, optionale Positionen und Fracht bleiben ausgeschlossen bzw. unverändert. Konservativer Abbruch auch bei Rundungsabweichungen, die sich aus historischen Snapshotdaten nicht centgenau erklären lassen.

12 lokale isolierte Prüfungen des neuen Vergleichsblocks mit synthetischen Objekten und Decimal-Rundungsstub erfolgreich (keine Odoo-Laufzeit). Native Regression in TestSabSchematicSwitchboard ergänzt (zwei widersprüchliche historische EK-Basen, keine Gesamtempfehlung, EP und Angebotssumme unverändert); native Kandidaten-CI noch offen. Keine vollständige Odoo.sh-/Rollenabnahme. GitHub-API verfügbar, direkter Git-Checkout und Odoo.sh-DNS nicht verfügbar; Chromium-Versuch mit Timeout ohne DOM; keine aktuellen Odoo.sh-Logs. Keine Produktivdaten, kein main, kein Merge.

Nächster Schritt: tatsächliche Kandidaten-CI prüfen und den vollständigen Angebots-/Auftragsprozess auf einem eindeutig synthetischen Odoo.sh-Entwicklungsbuild abnehmen.
