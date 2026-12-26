# Nachtragsentscheidung und native Rechnungsmaske – 19.0.5.178.100

Ausgang `671ffe7e15590b1c91c484f49f6d0c8d160367fb`, nur `agent/leitfaden-gesamtstand`.
Beide Ausgangsworkflows abgeschlossen/success (49353667494 / 49353667323).
Gelesenes Community-Joblog 151881498232: 365 native Odoo-Tests, 0 failed/0 errors;
5 PostgreSQL-Prüfungen und 2 Mindestbestandsproben PASS. Der separate
Projektaggregationstest hat den E2E-Pfad Teil-/Restzugang, Retoure,
Wiederherstellung, Ersatzlieferung und Rechnung erreicht, scheitert jedoch
weiterhin mit 7 statt 3 echten Bestellzeilen. Keine Aggregationsabnahme.

## Operative Änderung zu Punkt 13

Der alte Nichtabrechnungsnachweis verglich ausschließlich den Snapshot der
Beschaffungszeile. Eine abweichende oder einseitig entfernte physische
Einzelstücklistenzeile konnte damit weiter als entschieden gelten bzw.
nach Storno ganz aus der Abrechnungssperre fallen. Der neue gemeinsame
Scope-Resolver prüft Herkunft, Artikel, Mengen, Einheiten, EK und aktive
physische Zeilen. Unklare Doppelzuordnungen und einseitig entfernte Zeilen
bleiben offen; unveränderte dokumentierte Entscheidungen bleiben gültig.
Keine Migration oder Neuberechnung historischer Belege. Vor Entscheidung und
Buchungsprüfung werden beide Zeilenseiten unter den bestehenden Sperren
gelesen. Ein nicht übereinstimmender historischer Scope wird nur als
Klärungsbedarf erkannt, nicht automatisch korrigiert.

Im nativen Odoo-Rechnungsassistenten erscheinen getrennte Warnungen für
technische Nachtragsentwürfe und für beauftragte Ursprungsaufträge mit noch
offenen bzw. noch nicht abrechenbaren Nachträgen. Der vorhandene serverseitige
Schutz bleibt verbindlich. Entwürfe für zulässige Teil-/Abschlagsrechnungen
bleiben möglich; es wird weder eine Rechnung noch ein Auftrag automatisch
erzeugt, noch die alte Vertragsbasis ersetzt. Keine revisionsübergreifende
Abrechnung implementiert.

## Prüfung und Grenzen

Neun lokale isolierte Tests des neuen tatsächlichen Scope-Moduls erfolgreich;
Python-Syntax von neuem Modul und Testdatei geprüft. SHA der lokalen
Scope-Datei 6e7388e142f0371a679f45c473d281c5050c92df, Testdatei
0400a474455f47f80e0f9ab8342788639566f686. Modelldoppel, keine Odoo-Laufzeit.
Bestehende isolierte Prüfungen und zwei native E2E-Methoden erweitert:
physische Mengenabweichung bei unverändertem kaufmännischen Snapshot
(synthetischer, zurückgerollter Testfall) und effektive Rechnungsassistent-
View samt Warnzuständen. Kandidaten-CI und echte GUI/Rollenabnahme noch offen.
Odoo.sh DNS fehlgeschlagen; lokaler Chromium-Navigationsversuch timeout,
kein bestätigter authentifizierter Browser, keine Build-ID/Logs.
Keine Produktivdaten, keine historischen Buchungen, kein Merge/Force-Push.
Nächste Arbeit: native Aggregation mit durchgängiger Mehrfachallokation;
verbindliche NTG-Abrechnungsbasis bleibt offen.

Zusätzliche lokale Prüfung vor Veröffentlichung: die zwölf Tests der tatsächlichen
Nichtabrechnungs-Helferausschnitte mit der byteidentisch verifizierten Testdatei
`f0df21f8af8c7dd2febfd0a1d0a515cff99d04a8` bestanden. Beide neuen Regressionen
scheitern mit den unveränderten Ausgangs-Helfern (physische Menge geändert,
Beschaffungszeile einseitig entfernt). Insgesamt 21 isolierte Prüfungen.
Die vollständigen geänderten Odoo-Modelle/Views sind damit noch nicht installiert.
