# Native Materialpositionen: Artikelidentität und Bedarfseinheiten – 12.12.2026

Ausgang: da85f1061daede91dc211baaa3161fbb582bc663, Modul 19.0.5.178.41. Nur Entwicklungsbranch.
Isolierter SHA-basierter Kandidat, kein Merge/Force-Push, keine Produktivdaten,
keine Migration und keine Änderung historischer Lager-, Bestell- oder Rechnungswerte.

## Operative Änderungen

Die Einkaufsbedarfsliste und ihr Formular zeigten bislang die native
qty_received in der Bestelleinheit, neben der Menge in der Bedarfseinheit.
Jetzt werden bestellte und netto empfangene Mengen über den bestehenden
geprüften Projektübersichtshelper in der Bedarfseinheit angezeigt. Die
native fakturierte Menge bleibt unverändert und ist ausdrücklich als
Bestelleinheit beschriftet; die Bestelleinheit wird separat gezeigt.
Fehlerhafte historische Verknüpfungen/Einheiten werden kenntlich gemacht
und die betroffenen neuen Mengenfelder ausgeblendet, nicht umgebucht.

Eine zugeordnete native Bestellposition darf nicht auf einen fremden Artikel
oder eine inkompatible Einheit umgestellt werden. Prüfung über ORM-Constraints
bei Anlage/Änderung und erneut im vorhandenen Bestellfreigabe-Preflight.
Kompatible Verpackungseinheiten, Mengen-/Preisänderungen und ungebundene
manuelle Artikel/Textzeilen bleiben möglich. Der Materialbearbeitungsweg vor
der Bestellung bleibt erhalten. Keine zusätzliche Technikfreigabe.

## Nachweise und Grenzen

* Ausgangs-CI 48938527990 und 48938527826: success. Gelesener nativer Log:
  314 reguläre Tests und zwei verpflichtende Mindestbestandsproben ohne Fehler.
  Gesonderte native Aggregationsdiagnose weiterhin 7 statt 3 (KNOWN_FAIL).
* 11 isolierte Python-Prüfungen der tatsächlichen neuen Funktionskörper
  erfolgreich; Syntax der beiden neuen Python-Dateien geprüft.
* Native Regression für falsches Produkt bei Anlage/Änderung,
  inkompatible Einheit, kompatible Verpackung und Freigabevorprüfung ergänzt.
  Zwei bereits ausgewählte native Pack-/Rollen-Regressionen prüfen zusätzlich
  die neuen Bedarfsmengen nach Teil-/Restzugang und Retoure.
  Neue native CI, Rollen-/GUI-Abnahme zum Veröffentlichungszeitpunkt offen.
* Odoo.sh: tatsächlicher Chromium-Start, Navigation ERR_BLOCKED_BY_ADMINISTRATOR;
  DNS-Auflösung gescheitert. Keine authentifizierte Sitzung, Build-ID oder Logs.
  Direktes Git ebenfalls DNS-blockiert; Veröffentlichung über GitHub-Schnittstelle.
* Native Bestellaggregation, Mehrfachallokation, vollständige
  Rechnungsallokation und manuelle Verwendungs-/Nachtragskette sind nicht gelöst.
