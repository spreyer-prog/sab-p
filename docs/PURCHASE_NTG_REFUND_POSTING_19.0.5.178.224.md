# 19.0.5.178.224 – Vertragsbezogene Kundengutschriften vor Buchung prüfen

Stand: 20.12.2026. Nur agent/leitfaden-gesamtstand. Ausgang 01a28d16ba00845addb674ccdc0a6cf0530a963f, 19.0.5.178.223.

## Ausgangsnachweis

- [Schnelltests 50615838334](https://github.com/spreyer-prog/sab-p/actions/runs/50615838334): success, gelesene Logs 1880 Python, 21 JS.
- [Community 50615838304](https://github.com/spreyer-prog/sab-p/actions/runs/50615838304): success, Job 156182320497: 0 failed, 0 errors of 434 regulären Tests; 8 PostgreSQL-Tests, vier unabhängige ORM-Szenarien, beide Mindestbestandsproben PASS, tatsächlicher Matrix-GUI-Pfad einschließlich Technik, Einkauf, dauerhafter Lieferantenzuordnung, direkter Mengenänderung, Austausch und Entfernung PASS.
- Die getrennten nativen Aggregationsdiagnosen melden weiterhin KNOWN_FAIL_7_INSTEAD_OF_3 und KNOWN_FAIL_2_INSTEAD_OF_1. Success der regulären CI ist keine Gesamtfreigabe.

## Operativer Befund und Korrektur

Am nativen account.move._post-Einstieg werden verknüpfte Kundengutschriften bisher auf Firma, Währung und Rechnungskunde geprüft; die positionsbezogene Identitäts-, Einheiten- und Mengen-/Nettobetragsprüfung wird dagegen erst beim späteren Rechnungsversuch ausgeführt. Eine widersprüchliche Gutschrift darf nicht erst als gebuchte Historie auffallen oder eine nicht tatsächlich fakturierte Vertragsmenge erneut zur Abrechnung öffnen.

Gemeinsame, unveränderte Identitätsprüfung für gewöhnliche verknüpfte Rechnungs- und Gutschriftszeilen; neue Gutschriften zu ursprünglichen Aufträgen mit Einkaufs-NTG-Prüfung werden vor nativer Buchung gegen die tatsächlich netto fakturierte Positionsmenge und den positiven Positionsnettobetrag geprüft. Kumulierte bereits gebuchte Gutschriften reduzieren die verfügbare Korrekturmenge; mehrere gleichzeitig fällige Gutschriften werden zusammen geprüft. Ungebuchte Rechnungen finanzieren keine Gutschrift. Die vorhandene transaktionale Abrechnungssperre wird wiederverwendet. Native Abschlagszeilen, unverbundene Gutschriften, Aufträge ohne Einkaufs-NTG und historische Belege werden nicht umgewidmet. Negative Vertragspositionen erhalten keine positive Nettobetragsgrenze; die eindeutige Mengenprüfung bleibt. Besondere kaufmännische Gutschriften außerhalb des fakturierten Vertragsumfangs müssen getrennt geklärt werden; kein automatisches Umhängen der Zuordnung.

## Nachweis und Grenzen

14 lokale isolierte Prüfungen an rekonstruierten tatsächlichen Helferkörpern und synthetischen Testdoubles erfolgreich, Syntax dieser Fragmente und Testdatei geprüft. Die vorhandene native Rechnungs-/Gutschriftenregression ergänzt fünf echte Buchungs-Negativszenarien (mehrdeutige Zuordnung, Einheit, Menge, Betrag, kumulierte zwei Gutschriften) und erhält den gültigen Teilgutschrifts-/Ersatzrechnungspfad. Native Kandidaten-CI noch offen; lokale Prüfung ist kein Odoo-Lauf.

GitHub-API zugänglich; direkter Git-Checkout und Odoo.sh-DNS gescheitert. Chromium 144 konnte starten, Odoo.sh-Navigation ERR_BLOCKED_BY_ADMINISTRATOR, kein authentifizierter Browser, keine Build-ID/Enterprise-Logs. Keine lokale Odoo-/PostgreSQL-Laufzeit. SHA-basierter isolierter Kandidat, kein vollständiger Checkout. Keine Änderungen an main, Merge, Force-Push, produktiven oder historischen Daten; bestehender PR unangetastet.

Keine vollständige operative Bestellaggregation und keine revisionsübergreifende additive NTG-Abrechnung. Die native Abnahme der neuen SHA und die Enterprise-/GUI-Gesamtabnahme bleiben zwingend offen. Priorität danach bleibt der zusammenhängende Mehrfachallokationsumbau, nicht eine reine PDF-Gruppierung.
