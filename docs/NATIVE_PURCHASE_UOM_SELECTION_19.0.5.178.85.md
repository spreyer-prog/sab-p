# SAB-P 19.0.5.178.85 – Eindeutige Referenzeinheit im nativen Einkauf

Ausgang: 19.0.5.178.84, `5aeac3ad3e9a471a3cd9df225326580d74431758`. Ausschließlich agent/leitfaden-gesamtstand.

## Befund und Korrektur

Die vorherige operative Mengeneinheitenprüfung synchronisierte das Produkt pro Anforderung und prüfte es sofort; bei mehreren Anforderungen desselben Produkttemplates mit widersprüchlichen Lieferanten-/Bedarfseinheiten konnte ein späterer Datensatz die bereits geprüfte Referenzeinheit wieder ändern. Die bisherige Synchronisation betrachtete nur Lagerbewegungen einer einzelnen Variante, nicht bereits vorhandene native Bestellpositionen. Die bisherige Freigabe-/Versandprüfung erkannte eine geänderte Lieferanteneinheit nicht unmittelbar.

Die gemeinsame Vorauswahl wird jetzt vollständig und lesend geprüft, bevor Einheiten synchronisiert werden. Unterschiedliche Bedarfseinheiten derselben Produktvorlage sowie abweichende Lieferanten-/Bedarfseinheiten sind unzulässig. Nach Synchronisation erfolgt eine erneute Prüfung aller Positionen innerhalb eines Savepoints. Die bestehende Referenzeinheit wird bei vorhandenen nativen Bestellpositionen (einschließlich Entwurf) oder Lagerbewegungen einer beliebigen Variante nicht automatisch umgeschrieben. Die vorhandene Initialisierung verwendet nur einheitliche aktive Lieferanteneinheiten und dieselben Ausschlusskriterien über alle Varianten. Keine nachträgliche Änderung historischer Bestell- oder Lagerdatensätze. Bei offenen Bestellungen wird vor Freigabe und Versand auch die aktuelle Lieferanten-/Bedarfseinheit abgeglichen; zulässige kompatible native Verpackungseinheiten bleiben möglich. Preise, Mengen und vorhandene Zuordnungen werden nicht automatisch korrigiert.

## Nachweise

Ausgangs-CI: Schnelltests 49195032692 und Community 49195032601 abgeschlossen/success. Gelesene Logs: 1058 isolierte Python-Prüfungen (3 übersprungen), 352 native Tests ohne Fehler, fünf PostgreSQL-Paralleltests, beide Mindestbestandsproben PASS. Separate strikte native Aggregationsdiagnose: KNOWN_FAIL_7_INSTEAD_OF_3; der Gesamtworkflow ist deshalb kein Aggregationsnachweis.

21 lokale isolierte Tests der tatsächlich veröffentlichten Methodenkörper (neun Auswahl-/Synchronisationsprüfungen, zwölf bestehende/erweiterte Lieferantenquellenprüfungen) erfolgreich. Zwei isolierte Ausgangsverhalten reproduziert: Synchronisation schreibt trotz vorhandener RFQ-Position, alte Quellenprüfung akzeptiert geänderte Lieferanteneinheit. Python-Syntaxprüfung der fünf lokal rekonstruierten Kandidatendateien und der beiden neuen nativen Testmethoden erfolgreich. Die fünf lokal geprüften Dateien wurden über identische Git-Blob-SHAs abgeglichen. Zwei native Regressionen ergänzt (Bestellentwurf und geänderte Lieferanteneinheit, unzulässige Bestellerzeugung und nachfolgende korrekte Freigabe/Bestellung); Kandidaten-CI separat prüfen. Die SQL-Initialisierung wurde lokal syntaktisch in Python, nicht gegen PostgreSQL getestet.

## Grenzen

Authentifizierter GitHub-API-Zugriff; direkter Checkout scheitert an DNS-Auflösung github.com. Chromium/Playwright gestartet, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, kein authentifizierter Build-/Logzugriff. Kein lokales Odoo/PostgreSQL. Parallele SAB-P-Entwicklungsautomation als pausiert vorgefunden; keine neue Automation. Keine historische oder produktive Datenänderung, kein Merge/Force-Push.

Diese Korrektur schützt neue Bestellerzeugung und offene Freigabe vor Einheitenkonflikten, ist aber keine operative Mehrfachallokation. Native Bestellaggregation, vollständige revisionsübergreifende Abrechnung und Kundenlieferscheine bleiben offen. Gleichzeitige Stammdatenänderungen durch nicht kooperierende Schreibpfade und die manuelle Bereinigung widersprüchlicher Altzuordnungen sind nicht vollständig abgenommen. Odoo.sh- und GUI-/Rollenabnahme bleiben ausstehend.
