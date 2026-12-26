# Serverseitiger Bedarfsumfang – 19.0.5.173.0

Stand 10.12.2026. Ausgangs-HEAD `8081cec8097360070d2f86fe3c4934d8be8bf3a7`. Beide GitHub-Workflows erfolgreich:
[Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48445940366),
[Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48445940335).
Kein Odoo.sh-Commitstatus.

Die private Diagnose ermittelt die Menge aktiver, nicht optionaler Bedarfe
zum konkreten Artikel und zur Lagerfirma serverseitig (open/ordered).
Eine fehlende Auftragszuordnung wird konservativ einbezogen. Die sichtbare
Zeilenzahl muss der erhöht gelesenen Gesamtzahl entsprechen. Es werden
weder versteckte Geschäftsdatensätze noch die erhöhte Zahl ausgegeben.
Erhöhte Einzeldatensatzlesevorgänge betreffen nur die privaten Nachweise.
Alle Bedarfe müssen mit den aktuellen expliziten Lagerrevisionen
übereinstimmen, auch wenn sie anschließend einem anderen Lager zugeordnet
werden. Nur die validierte Zielgruppe geht an die bestehende physische
Fehlmengendiagnose.

Sechs isolierte Tests mit ORM-Doubles und Python-Syntax bestanden. Keine
echte Odoo-ORM-Prüfung dieses neuen Bausteins vor dem Commit.
Keine Reservierung, Bestelländerung, zusätzliche technische Freigabe,
Migration oder operative Anbindung.

Grenzen: Bestellte und historisch gebundene Bedarfe werden vom bisherigen
Aktualitätsadapter noch abgelehnt, ebenso fehlende Nachweise. Das ist
bewusst konservativ, keine vollständige operative Bestandsplanung.
Der Zeilenzahlvergleich ist auf das Suchprädikat und die jeweilige
Transaktionssicht begrenzt; er beweist weder Vollständigkeit der übrigen
Evidenz noch Serialisierung. Insbesondere fehlen die Prüfung nicht
abgebildeter historischer Artikelzuordnungen, offene bestätigte Zugänge,
RFQ-Deckung und echte ORM-/Record-Rule-Tests. Kein Produktivzugriff.
