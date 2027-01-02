# Artikel-Ampel – Summenregel für geteilte Bestellpositionen (19.0.5.134.0)

Stand 08.12.2026. Ausgangs-HEAD `fe24e8c9525421ce4e39dbfb810eb197331b5dd6`. GitHub-Schnelltests 48026235925 und Community-Integration 48026235942 erfolgreich; kein Odoo.sh-Commitstatus am Ausgangs-HEAD. Veröffentlichte Agentenbranches und offene PRs geprüft; unveröffentlichte Arbeitskopien sind nicht einsehbar.

## Implementierung

Die reine Python-Funktion `aggregate_signal_demand` fasst serverseitig zu liefernde, bereits in die Artikelreferenzeinheit umgerechnete Materialpositionen je Firma, Bestellung und Produktvariante zusammen. Sie gibt die exakte Summe, die sortierten Positions-IDs und die notwendige Freigaberolle zurück. Zwei gelbe Positionen mit je sechs Stück bei Höchstmenge zehn erfordern zusammen eine Einkaufsleitungs-/Geschäftsführungsentscheidung. Genau zehn bleiben ohne zusätzliche Ampelfreigabe. Rot verlangt Geschäftsführung, Grün keine zusätzliche Ampelfreigabe. Doppelte Positions-IDs, widersprüchliche Regeln/Referenzeinheiten/Firmen und ungültige Mengen werden abgewiesen. Die Summenberechnung verwendet exakte rationale Addition statt einer vom Decimal-Kontext abhängigen Rundung.

## Abgrenzung und noch notwendige Einbindung

Bewusst noch keine Änderung an den aktiven Odoo-Modellen, Anträgen, Freigabeschlüsseln, Bestellübergängen, Lagerbuchungen oder E-Mail-Versand. Gruppierung gilt pro Bestellung und Produktvariante; eine bestellungs- oder variantenübergreifende Höchstmenge ist keine stillschweigend eingeführte Geschäftsregel.

Der nächste Schritt muss die Vollständigkeit des Positionssatzes in derselben Transaktion sichern. Nur Lesen unter Elternzeilensperre genügt bei konkurrierenden Positionsinserts und wiederholbarer Lesesicht nicht als Nachweis: Änderungen der Mitgliedschaft (Anlegen, Umhängen, Entfernen) und der relevanten Positionswerte müssen über eine konsistente Sperr-/Revisionsstrategie mit der Bestellprüfung serialisiert werden. Der Freigabeschlüssel muss die gesamte Gruppenzusammensetzung und ihre relevanten Revisionen abbilden. Andernfalls wäre eine Einzelpositionsfreigabe bei geänderter Gruppensumme wiederverwendbar. Die bestehende V2-Einzelprüfung und ihre Auditdaten bleiben unverändert. Kein Eingriff in historische Bestellungen, keine pauschale zweite technische Freigabe.

## Tests

Sieben isolierte Python-Tests lokal erfolgreich (Grenzfall, Mengenaufteilung, exakte Summen auch bei niedriger Decimal-Präzision, Trennung nach Firma/Bestellung/Variante, Grün/Rot, ungültige Werte, widersprüchliche Identitäten/Regeln). Beide neuen Python-Dateien lokal kompiliert und ihre Git-Blob-SHAs mit den getesteten Dateien abgeglichen. Der bestehende GitHub-Quickcheck erfasst die neue Testdatei automatisch per unittest discovery. Kein lokaler Odoo-Lauf, keine echte Paralleltransaktionsprüfung, kein Odoo.sh-Integrationsnachweis für diese Version.
