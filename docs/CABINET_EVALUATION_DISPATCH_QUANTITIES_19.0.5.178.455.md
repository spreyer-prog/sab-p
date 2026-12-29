# Verteilerauswertung – Liefermengen unabhängig vom Wertnachweis (19.0.5.178.455)

Ausgang: 2bfe8da16ec669d73453505dd786cb05e2a06015. Community-Integration 52452116985 und Schnelltests 52452116943 erfolgreich; Job 162260511054 meldet die Aggregationsproben, Mindestbestandsprüfung und Matrix-/Einkaufs-GUI erfolgreich. 

Bisher konnten Direktlieferungen in der Verteilerauswertung keine nachgewiesenen Liefermengen anzeigen; bei eingelagerten Verteilern waren Mengen vom vollständigen kaufmännischen Wertnachweis abhängig. Die Auswertung nutzt nun separat die vorhandenen verknüpften nativen Bewegungen und die bestehende Lieferhistorienprüfung. Lagerstückzahl nur bei übereinstimmendem physischen Bestand; Direktlieferung ohne Einlagerung ausdrücklich nicht anwendbar. Entwürfe, netto gebuchte Lieferungen und offene Vertragsmenge inkl. Entwürfen getrennt sichtbar. Rechte und Firmenbezug bleiben erhalten; keine neue Buchungslogik, keine automatische Wertkorrektur, keine Änderung historischer Belege. Nicht eindeutige Mengen bleiben offen.

Gezielte lokale Syntaxprüfung des neuen Methodenfragments und sechs isolierte Prüfungen mit Recordset-Testdoubles erfolgreich (Methoden-FNV1a 5c6f89dc). Bestehende native Fertigprodukt- und Direktlieferungsregressionen erweitert; native Kandidaten-CI und GUI noch nicht ausgeführt. GitHub-API erreichbar; direkter Git-Checkout und Odoo.sh-DNS fehlgeschlagen, isolierter Chromium-Start ohne Seiteninhalt; keine authentifizierte Sitzung oder Build-/Serverprotokolle, keine lokale Odoo-Runtime. Keine Produktivdaten, kein main, kein Merge.

Nächster Schritt: tatsächliche native Kandidaten-CI auswerten, aktuelle Odoo.sh-GUI und zusammenhängenden Prozess abnehmen.
