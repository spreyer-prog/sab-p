# Gesperrter Versand-Snapshot 19.0.5.150.0 – 09.12.2026

Ausgangs-HEAD `2bd94ca945d287066d371a3671002705dccc0edc`; [Schnelltests](https://github.com/spreyer-prog/sab-p/actions/runs/48201135878) und [Community-Integration](https://github.com/spreyer-prog/sab-p/actions/runs/48201135822) erfolgreich. Kein Odoo.sh-Commitstatus.

## Umsetzung

Die private Methode `purchase.order._sab_locked_dispatch_signal_snapshot()` liefert Gruppenfreigabeschlüssel und Signal-Digest für genau eine Bestellung aus dem identischen vollständigen, gesperrten Bestellpositionsstand. Sie nutzt den vorhandenen Resolver einschließlich Flush, Cache-Invalidierung, Positions-/Scopesperren und zweiter Mitgliedschaftsabfrage. Auch bei einer leeren Bestellmitgliedschaft gehen Firmen-/Bestellidentität und beide Kopfrevisionen in den Digest ein. Leserechte und Firmenzuordnung werden vor und nach den Sperren geprüft. Anzeige-/Notizzeilen sind keine Mengenpositionen. Die bestehenden Methodenaufrufe und ihr Rückgabepaar bleiben unverändert.

Keine neue operative Sperre, keine Prüfung der gespeicherten Freigabeentscheidungen durch diese Methode, keine Persistenz, keine SMTP-Aktion oder Migration. Keine Änderung der Angebotsbasis oder Buchungs-/Bestellhistorie. Keine zweite Technikfreigabe.

## Tests und Grenzen

- Originaldateien im isolierten Arbeitsstand per Git-Blob-SHA abgeglichen; Python-Syntax aller drei geänderten Python-Dateien geprüft.
- 7 neue isolierte Tests mit ORM-Doubles erfolgreich: identische Mitgliedschaft, Kopf bei leerer Mengenliste, unveränderter bestehender Rückgabevertrag, abweichende Mitgliedschaft, Firmenwechsel vor/nach Sperren, Singleton, ungültiger Digest. Der Hash-Helfer ist hier simuliert; dessen reine Tests existieren separat aus .149.0.
- Zwei Odoo-Tests ergänzt: Grün-Mengenänderung und Rückänderung, leere und rote Mitgliedschaft mit Rückänderung. Die Klasse ist in der Community-CI ausgewählt; lokal fehlt Odoo/PostgreSQL. Keine echte Sperr-/Paralleltransaktion und kein Enterprise-Upgrade nachgewiesen.
- Nicht veröffentlichte parallele Arbeitsstände sind nicht einsehbar. Keine Produktivdaten verwendet.

## Nächster Schritt

Beleginhalt (Preise, Währung, Lieferant, Liefer-/Zahlungsbedingungen, Texte), tatsächliche Anlagenbytes und Empfänger getrennt binden. Vor einer operativen Queue-Sperre geschützte persistente Versandzuordnung und Freigabeprüfung anhand des identischen Snapshots implementieren. Retry, Teilversand, alte Mails, interne Kommunikation und Standardbestellungen gesondert absichern.
