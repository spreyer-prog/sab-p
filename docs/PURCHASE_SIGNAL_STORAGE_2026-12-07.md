# Artikel-Ampel: Speicherschlüssel und Entscheidungsübergänge

Stand 07.12.2026; Ausgangs-HEAD 434c99e20a2bdc3c157ba7fb4cd68c272ba4fa6c, Modulversion 19.0.5.121.0. Fortsetzung von [Entscheidungskern](PURCHASE_SIGNAL_POLICY_REFERENCE_2026-12-07.md). Unabhängiges, isoliert testbares Paket. Keine Modellregistrierung, keine Änderung von Manifest, ACLs, Bestellmengen, Angeboten oder Historie. Kein Produktivzugriff.

## Umsetzung

- Versioniertes, kanonisches Textformat für den später persistenten Freigabeschlüssel; keine verlustbehaftete Float-Konvertierung. Dezimalmengen mit bloß unterschiedlichen Nachkommastellen bleiben gleich, tatsächliche Mengenunterschiede bleiben auch bei niedriger Decimal-Präzision unterscheidbar. Unternehmens-, Bestell-, Positions-, Artikel-, Einheiten-, Regel- und Revisionsidentität bleiben Bestandteil.
- Vorbereitung eines offenen Antrags mit Pflichtbegründung und abgeleiteter Rolle.
- Ausschließlich der Übergang pending -> approved/denied ist zulässig. Keine Wiederöffnung durch diesen Helfer, keine Entscheidung einer fachfremden Rolle und kein Akzeptieren einer nicht mehr passenden Positionsreferenz. Bei Rot kann nur die Geschäftsführung entscheiden.
- Eine gespeicherte Freigabe ist nur dann verwendbar, wenn sie exakt dem neu aus Serverdaten ermittelten Schlüssel entspricht und ausdrücklich approved ist. Fehlende, veraltete, unbekannte oder unzulässige Daten werden nicht als Freigabe gewertet.

## ORM-Vertrag, noch nicht implementiert

Der nächste persistente Odoo-Antrag muss den Schlüssel ausschließlich serverseitig erzeugen, die reale Benutzeridentität und Zeit erfassen sowie die Entscheidung und den Antrag gegen direkte Schreib-/Löschzugriffe schützen. Antrag und fachliche Revisionen unter derselben Sperrordnung prüfen; parallele Entscheidungen atomar ausschließen. Bei einem neuen Antrag muss der frühere Antrag nachvollziehbar bestehen bleiben. Pro aktuellem Schlüssel darf höchstens ein offener Antrag entstehen; eine spätere Ablehnung oder neue Beantragung darf eine ältere Genehmigung desselben Schlüssels nicht versehentlich als aktuell erscheinen lassen. Die ORM-Suche muss daher den eindeutig aktuellen Antrag bestimmen, niemals beliebig irgendeinen genehmigten Datensatz auswählen. Die im Helfer übergebenen Rollen, Zustände und Schlüssel sind keine vertrauenswürdigen RPC-Parameter. Der Helfer erteilt keine ACL, speichert keine Entscheidung und blockiert noch keinen realen Bestell-/Versandpfad. Benachrichtigung, revisionssichere Sperren, UI und Integrationstests bleiben offen.

## Abgrenzung zum vorherigen Paket

Der Quellcodebefund zum reinen Bestellfreigeber wurde bestätigt: sab_supplier_confirmation.py ruft nach super().button_approve() den Positionssnapshot auf, während der Positions-Guard in sab_odoo_purchase_approver_edit_security.py alle Schreibvorgänge eines reinen Freigebers an SAB-P-Positionen zurückweist. Ein tatsächliches ORM-Ergebnis ist nicht nachgewiesen. Keine Ausweitung der Schreibrechte und keine Änderung der bisherigen Snapshot- oder AB-Logik ohne separaten Integrationstest. Insbesondere muss bei einem Folgepaket die Unterscheidung zwischen bewusst freigegebenem EK 0 und einem fehlenden historischen Snapshot erhalten bleiben; ein bloßer Wahrheitswerttest kann diese Zustände nicht unterscheiden. Kein rückwirkendes Auffüllen unbekannter Historie aus später veränderten Bestellwerten.

## Nachweis

Lokal 11 neue unittest-Testmethoden erfolgreich; Python-Kompilierung des neuen Helfers, der Tests und der referenzierten Policy erfolgreich. Die lokale Policy entspricht dem Git-Blob d8c3605266042cbe509a6257adda4b146abd98dd des Ausgangs-HEADs. Reproduzierbar mit python -m unittest discover -s addons/sab_project/tools -p test_purchase_signal_storage.py -v . Der Ausgangs-HEAD hatte einen erfolgreichen GitHub-Actions-Lauf 47849243822 und keine GitHub-Commitstatusmeldungen von Odoo.sh. Im aktuellen Arbeitscontainer ist Odoo nicht installiert; keine Odoo-Transaktionstests oder Upgrades durchgeführt. Das bekannte Log zu Build 43465180 ist historisch und kein Nachweis für dieses Paket. GitHub CI für den neuen Commit separat kontrollieren.
