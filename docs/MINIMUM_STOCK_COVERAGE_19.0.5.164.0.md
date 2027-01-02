# Native Beschaffungsdeckung – 19.0.5.164.0

09.12.2026. Ausgangs-HEAD 1264b51b7dbb1a02216b7f58a0b0fc3e5e5e6195; ausschließlich agent/leitfaden-gesamtstand.

Die bisher getrennten Leseschnittstellen für native bestätigte Wareneingänge
und offene RFQs werden in einer gemeinsamen, weiterhin rein diagnostischen
Berechnung verbunden. Die bisherige Receipt-Schnittstelle behält ihren
Rückgabetyp; die neue Evidence-Schnittstelle liefert zusätzlich Bestellkopf
und Bestellposition. Mehrere echte Backorders einer Position sind zulässig;
doppelte Bewegungen und Bestellpositionen, widersprüchliche Kopf-/Positions-
Identitäten zwischen Entwurf und bestätigtem Zugang sowie unpassende
Bedarfsbindungen werden abgewiesen. Firmen, Lager, Produktvarianten und
Referenzeinheiten bleiben getrennt.

Die neue Funktion plan_native_purchase_coverage berechnet zwei ausdrücklich
getrennte Szenarien: bestätigte Zugänge und bedingte Deckung, falls die RFQs
bestätigt werden. Physischer Fehlbestand und freie Bestände bleiben unverändert;
Entwürfe sind keine Reservierungen. Beispiel: 12 Stück physischer Fehlbedarf,
6 bestätigte offene Zugänge, Mindestbestand 5, 11 Stück offene RFQs.
Bestätigt fehlen rechnerisch 6 Stück Bedarf und 5 Stück Auffüllung; falls alle
RFQs bestätigt werden, deckt der geplante Zugang beides. Die Diagnose legt
keine Bestellung an und weist keinem Bedarf automatisch Zusatzmengen zu.

Die Rechnung ist eine Summenbetrachtung je Geltungsbereich und keine
projektbezogene Zuteilung. Sie verlangt eine vollständige, gemeinsam gesperrte
Momentaufnahme aller Bruttofehlmengen und freien Bestände; Bestellbezüge
müssen konsistent sein. Sichtbare ORM-Zeilen beweisen keine Vollständigkeit.
Alte Spiegel/Reservierungen, native Quant-Verrechnung und mehrstufige
Lagerwege sind vor operativer Aktivierung separat zu klären. Der persistente
Lagerbezug und gemeinsame Sperrordnung bleiben offen. Keine Aktivierung im
Bestellpfad, keine Datenmigration oder Änderung der Historie.

## Nachweis
Ausgangsversion 163.0: beide GitHub-Workflows erfolgreich:
https://github.com/spreyer-prog/sab-p/actions/runs/48319455522
und https://github.com/spreyer-prog/sab-p/actions/runs/48319455439 .
Keine GitHub-Odoo.sh-Statusmeldung zum Ausgangscommit; keine authentifizierte
Odoo.sh-Sitzung oder lokale Odoo-Datenbank in diesem Lauf.

Python-Syntaxprüfung der lokalen Python-Dateien und 12 neue isolierte
Regressionstests bestanden (reine Rechnung und ORM-Doubles).
Geprüfte unveränderte Basisblobs: Planer 860d6ec6e9fb931e0768d175c9922f1a6e6d2dfe,
RFQ-Adapter 11c96d82a4b9b6b8bbd9c8416553d0fa9ccdca67,
Ausgangs-Receipt-Adapter da299fc2d4e52a13d69574757925230e74d4aaab.
Geprüfte neue Blobs: 3b2705c0af32ca96965ea3ee792c1dadc53c55d1,
0c8a1032161b8d6a81bbf442f7198bbaf37b8b8b,
469d02a445db416f8bcb30282d082e3e2f32fbbe.
GitHub-Community-Integration und Odoo.sh-Nachweis des neuen Pakets separat
prüfen. Die unveränderte bisherige Schnittstelle bleibt in den vorhandenen
Integrationstests abgedeckt; die neue Diagnose benötigt später einen echten
Odoo-Transaktionstest über RFQ-Bestätigung und Backorder.

Nächster Schritt: vollständige native Quant- und Bedarfssicht, verbindlicher
persistenter Lagerbezug für neue Bedarfe, Abgleich mit historischer
Reservierung und transaktionssichere operative Anbindung. Angebots-EK,
Technikfreigabe, Artikelampel und Lieferantendialog bleiben unverändert.
