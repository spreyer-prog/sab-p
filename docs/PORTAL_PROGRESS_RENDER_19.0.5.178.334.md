# Kundenportal: Fortschrittsanzeige nach echtem HTTP-Fehler – 19.0.5.178.334

Ausgang: 534df0baaf74834e811001be4b01ec9db5c68dce, .333; ausschließlich agent/leitfaden-gesamtstand.

## Tatsächlicher Befund
[GitHub-Schnelltests 51788773644](https://github.com/spreyer-prog/sab-p/actions/runs/51788773644) completed/success; [Community 51788773650](https://github.com/spreyer-prog/sab-p/actions/runs/51788773650) completed/failure. Direkt gelesener Job 160105013420: 1 failed, 0 errors of 527 tests. Synthetisches Kundenkonto /de/my/home antwortete 200, /my/sab-projects 500. QWebError im Template sab_project.portal_sab_projects: ValueError: incomplete format; ausgeführter Attributausdruck 'width: %s%' % status.progress_percent. Quell-XML enthält %% an beiden Stellen, der Fehlerlog zeigt tatsächlich nur ein Prozentzeichen im Formatstring.

## Operative Korrektur
Projektübersicht und Projektdetail erzeugen die CSS-Breite jetzt durch String-Verkettung statt Prozentformatierung. Beide Pfade korrigiert, keine Änderung an Status-, Freigabe-, Rollen- oder Downloadlogik. Bestehende echte HTTP-Zwei-Kunden-Regression um sichtbaren Fortschritt 0/57/100 Prozent in Liste und Detail und Rücknahme/erneute Freigabe bei Meilensteinänderung ergänzt. Bestehende Prüfungen fremder Projekte/Dokumente unverändert.

## Prüfungen
Lokal den tatsächlich protokollierten Ausdruck bei 0, 57, 100 reproduziert (drei ValueError), Kandidat jeweils exakter CSS-Wert. XML-Attribut und Python-Ausdruck syntaktisch geprüft, vollständiger neuer HTTP-Test per Python AST geprüft; dessen UTF-8-FNV1a 98882fe2 entspricht dem Kandidaten. Keine lokale Odoo-/PostgreSQL-Runtime. Echte neue HTTP-/Community-CI noch offen; keine Behauptung, dass die Kandidaten-HTTP-Regression bereits bestanden ist. Bestehende CI unverändert.

## Arbeitsumgebung und Übergabe
GitHub-API erfolgreich, SHA-fixierter isolierter API-Arbeitsstand, kein vollständiger lokaler Git-Checkout. PR #1 auf demselben Ausgangs-HEAD, nicht gemergt. Direkte DNS-Auflösung github.com und www.odoo.sh fehlgeschlagen; isolierter Chromium-Aufruf der aktuellen Branch-Projektseite nach 12 Sekunden ohne DOM beendet (D-Bus-Fehler im stderr); keine übernommene authentifizierte Sitzung, Build-ID oder install.log/odoo.log verfügbar. Kombinierte Commitstatusliste für Ausgang leer. Keine Subagenten. Hauptdokumente, kompakte und Detail-Benutzerabnahme, Stock-UoM-Übergabe, Branch-Abnahme und Fertigungs-/Protokollsammelstand abgerufen; nicht sämtliche historischen Detailreferenzen einzeln vollständig ausgewertet. Kein main, Merge, Force-Push, Zugriff auf Produktivdaten oder Änderung gebuchter Historien.
Nächster Schritt: tatsächliche neue Community-HTTP-CI und Projektanlage in aktuellem Odoo.sh-Build prüfen; kaufmännische Nachkalkulation: bestehende _compute_values liest sab_offer_amount (Summe nicht stornierter Angebote inklusive Umsatzsteuer), nicht die verbindliche Netto-Vertragsbasis. Diese separate fachliche Korrektur bleibt offen; vor Änderung Revisions-/NTG-Basis und Währungsbezug prüfen. Vollständige Abnahme nicht erreicht.
