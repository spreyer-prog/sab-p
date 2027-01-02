# 26.12.2026 – Einkauf: Arbeitsvorrat, Bestellübersicht und CI-Reparatur

Ausgang: 41ead8840856abdbd2ebe016594e826a6bb20ccb, Modul 19.0.5.178.360. Nur Entwicklungsbranch, keine Produktivdaten.
- Bestelldashboard beginnt mit offenen Vorgängen (einschließlich Entwürfen und nicht versandten Freigaben), absteigend nach Bestellnummer; Filter bleibt entfernbar.
- Freigegebene Materiallisten beginnen mit ungedecktem Einkaufsbedarf. MA-Nr., Übergabedatum, Bestellnummern/-status und vorhandener Link auf lesbare Bestellungen sichtbar. Fehlendes Modifier-Feld sab_has_orders ergänzt.
- Vorhandenen Excel-Exportknopf in der Gesamtstückliste wieder eingebunden. Keine neue Exportlogik.
- Ausgangs-Schnelltest 51942422602: 2093 Python-Prüfungen, 13 Errors in alten isolierten Fixtures (neue Versand-/Übergabefelder und Receipt-Rollengate) bzw. entfernter Exportknopf. Fixtures ergänzt; neue Negativfälle für nicht übergebene Stücklisten, fehlenden Bestellversand und direkten Wareneingang ohne Lagerrolle. Keine Abschwächung der operativen Versand-/Buchungssperre.
- Die beiden Listen sind weiterhin separate Ansichten; die dauerhaft angeheftete obere Arbeitsliste auf derselben Seite bleibt offen. Keine vollständige Benutzerabnahme.
- Direkter Git-Checkout und Odoo.sh-DNS im Lauf nicht verfügbar; Chromium ohne authentifizierbaren Seitenzugriff; lokale Odoo-Runtime fehlt. GitHub-Connector liest feste Ausgangs-SHA. Kandidaten-CI und Enterprise-GUI getrennt prüfen; keine früheren Testergebnisse als Abnahme dieser Version ausgeben.
