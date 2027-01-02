# Artikel-Ampel: ORM-Abhängigkeiten – 19.0.5.132.0

08.12.2026; Ausgangs-HEAD `9d22ba5324ab1b8d242bc54b6defd8fc8676c439`. Ausschließlich Entwicklungsbranch.

## Befund und Korrektur

Odoo.sh-Build 43534176 meldete vier wiederkehrende UserWarnings: die dynamischen Many2one-Felder sab.project.bom.line.sab_signal_product_id und sab.bom.material.group.odoo_product_id sind in den beiden Related-Feldpfaden für Ampelfarbe und Höchstmenge nicht durchsuchbar. Die Rückwärtsermittlung betroffener Datensätze erfolgt deshalb nun explizit über die zugrunde liegenden Produktrelationen, einschließlich des Legacy-Fallbacks. Die dynamischen Produktfelder bleiben als direkte Cache-Abhängigkeiten und als bisherige Related-Lesepfade erhalten, jedoch nicht als Zwischenglieder der Rückwärtssuche. Die Materialgruppe berücksichtigt zusätzlich Änderungen der Legacy-Produktverknüpfung in ihrem eigenen Compute.

Keine neue persistierte Ampel, kein neues gespeichertes Produktfeld, keine Migration, keine Änderungen der Angebots-/Technikreferenzen, Bestellungen, Reservierungen, Freigaben oder Buchungen. Kein Unterdrücken von Warnungen. Das Auslesen der Ampel ist weiterhin keine Genehmigung. Bewusste Abgrenzung: verbindliche Bestell- und Versandsperren werden separat nach den erforderlichen Transaktions- und Einstiegspunktprüfungen implementiert.

## Nachweise / Abnahme

- Ausgangscommit: GitHub Schnelltests 48007205323 und Community-Integration 48007205274 erfolgreich. Nutzer meldet null Errors im Odoo.sh-Protokoll; Abschluss inklusive Failures und eindeutige SHA-Zuordnung nicht verifiziert.
- Drei isolierte AST-Prüfungen lokal erfolgreich auf neuem Anzeigequellcode und exaktem geänderten Compute-Decorator-Ausschnitt; vollständiger Modulquellcode und vollständige Schnelltests erst in CI. Drei neue Odoo-Regressionen in der bereits durch Community-CI ausgewählten Klasse TestMaterialControl: auflösbare Rückwärtspfade, gelbe Grenz-/Farbänderung mit vorgehaltenem Cache, technischer Artikelaustausch. Methoden-Syntax lokal geprüft; echte Datenbankausführung noch offen.
- Zusätzlich in Odoo.sh: Warnungsfreiheit im Buildlog, Produktwechsel im Einkaufswizard, Legacy-Fallback, keine unbeabsichtigte Änderung vorhandener Stücklisten-/Kostenwerte, Browseranzeige nach Reload. GitHub Community-Installation ist kein Odoo.sh-Enterprise-Upgrade.
- Keine lokale vollständige Git-Verbindung (DNS), keine Odoo-Laufzeit. SHA-fixierte GitHub-Dateien und erwarteter HEAD vor Ref-Aktualisierung; keine Kenntnis unveröffentlichter Agenten-Arbeitsstände.
