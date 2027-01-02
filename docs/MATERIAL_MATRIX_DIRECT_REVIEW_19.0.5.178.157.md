# Direkte technische Freigabe aus der Materialmatrix – 17.12.2026

Ausgang: 2309015a23bee2718193c32fafda5f301a963bee, Version 19.0.5.178.156.
CI: Schnelltests 49987172685 erfolgreich; Community 49987172717 insgesamt fehlgeschlagen,
reguläre 395 Odoo-Tests jedoch 0 Fehler. Reale GUI: UV1=6, UV2=6, UV3=9, Angebotsbasis 180,
aktuell 210; Kostenvergleich UV3 60/90. Danach wurde der bisherige x2many-Zeilenlocator
nicht gefunden (0 statt 1), kein Freigabe-RPC. Screenshot und Jobprotokoll geprüft.
Die genaue Ursache des fehlenden Locators ist nicht nachgewiesen.

Neuer Bedienweg: Auftrag → Materialmatrix öffnen → Material-EK je Verteiler und gesamt
→ konkreter Verteiler – Technik prüfen und freigeben. Direkter Link nur für bearbeitbare
Entwürfe bei Technikrollen; Server prüft erneut Rolle, Auftrag, Zustand und Schreibrechte
und ruft den bestehenden Kostenfreigabedialog auf. Kein neuer Freigabestatus, keine
automatische Freigabe, keine Änderung an Angebotsbasis, Lager- oder Bestellbuchungen.
Aktionsleiste außerhalb der Kostentabelle; bestehendes Tabellen-/Exportschema bleibt.
Reguläre GUI-Prüfung klickt den echten neuen Link und prüft UV3-Freigabe, unveränderte
UV1/UV2, Revision und Verschwinden des freigegebenen Links. Native Rollen-/Scope-Regression
und isolierter Render-Test ergänzt. Lokal fünf Tests rekonstruierter neuer Python-
Methodenkörper mit Testdoppeln bestanden; keine lokale Odoo-Runtime.
Neue CI und Enterprise-Abnahme offen. Chromium lokal gestartet, Navigation zu Odoo.sh
mit ERR_BLOCKED_BY_ADMINISTRATOR abgewiesen. Keine Build-ID, keine Enterprise-Logs.
GitHub API erreichbar; direkter Git-Checkout wegen DNS nicht verfügbar. Kandidat auf
isoliertem unveränderlichem Commit-Baum erstellt; ausschließlich Fast-forward mit
erwartetem Remote-HEAD vorgesehen.

Bestellaggregation weiterhin 7 statt 3 und 2 statt 1 (separate native Diagnosen).
Revisionsübergreifende Nachtragsabrechnung und vollständige Abnahme offen.
