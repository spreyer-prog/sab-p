# Versandaufnahme-Persistenz 19.0.5.155.0 – 09.12.2026

Ausgangs-HEAD `cc3269aeb034f275c538e035924b500d86c84615`. Beide GitHub-Workflows erfolgreich; kein Odoo.sh-Commitstatus.

## Implementierung

Privates Modell `sab.purchase.dispatch.binding` mit einer einmaligen, unveränderlichen Aufnahme pro Mail. Speichert nur numerische Snapshot-IDs (Firma, Bestellung, Mail, Nachricht, aufnehmender Benutzer), UTC-Zeit und drei SHA-256-Digests (Signal, Beleg, vorbereitete Mailvarianten). Keine Anlagenbytes, Mailtexte oder Adressen im Auditdatensatz. Keine Fremdschlüssel auf Auto-Delete-Mails oder Geschäftsbelege, keine Datenmigration und kein Schreibzugriff auf bestehende Bestellungen. Direkte create/write/unlink-Operationen sind gesperrt; keine öffentliche ACL oder UI. Eine mögliche Registry-Warnung wegen bewusst fehlender ACL bei der Integration prüfen.

Die private Methode `_sab_record_prepared_candidate` akzeptiert ausschließlich einen Mail-Datensatz aus demselben Environment und eine bereits vorbereitete Variantenliste aus einem zukünftigen vertrauenswürdigen Aufrufer. Sie prüft Leserechte, Einkaufsrolle, Firma und offene SAB-P-Bestellung, fordert die aktuelle Artikel-Gruppenfreigabe an und verwendet danach den bestehenden gesperrten Signal-/Dokument-/Mailadapter. Firmen- und Leserechte werden vor Persistenz erneut geprüft. Erst danach wird der Snapshot mit geleertem Kontext im privaten Store angelegt; SQL-Unique-Constraint schützt zusätzlich gegen doppelte Mailaufnahmen. Ein erneuter Versuch darf den früheren Kandidaten nicht überschreiben. Der Transaktionsaufrufer muss einen möglichen Unique-Konflikt zurückrollen.

**Keine Versandfreigabe:** Der Datensatz ist lediglich ein Kandidat für die spätere Prüfung. Keine automatische Aufzeichnung beim Erstellen oder Senden einer Mail, keine neue SMTP-Sperre, keine neue Freigaberolle. Ein Hash der aktuellen Bestellung beweist noch nicht, dass die zugehörige PDF aktuell ist. Auch eine interne Nachricht kann technisch auf eine Bestellung zeigen. Herkunft, Mail-/Anlagensperren, Identität der tatsächlich versendeten Bytes und Empfänger müssen durch einen späteren vertrauenswürdigen Pfad sichergestellt werden; weder Kontextflags noch Betreff/Template allein genügen. Kein Umgehen über Kopieren einer Altbindung, kein automatisches Wiederbinden bei Retry. Bestehende Historie und Standardmail bleiben unverändert.

## Tests und nächste Abnahme

8 isolierte Regressionstests bestanden (AST-Ausführung der tatsächlichen Modellmethoden mit simulierten ORM-Aufrufen): strikte IDs/Digests, Capture und Auditwerte, direkte Mutation, fehlende Freigabe, fremde Firma, falsches Modell/geschlossene Bestellung/anderes Environment, Doppelaufnahme, erneute Firmenprüfung. Syntax beider Dateien bestanden; lokale Git-Blob-SHAs stimmen mit den erzeugten GitHub-Blobs überein. Kein echtes Odoo-/PostgreSQL- oder Paralleltransaktionsergebnis. Nicht veröffentlichte Arbeitsstände sind nicht einsehbar. Kein Odoo.sh-Logzugriff.

Nächster Schritt: tatsächliche Odoo-Registry- und ACL-Regressionen, dann explizite Lieferantenversand-Herkunft und nachweislich aktuelle PDF beim Erzeugen der Queue-Mail. Für Versandprüfung Bindung unter Mail-/Anlagensperren erneut vergleichen, Altmail, Queue-Splitting, Retry, Teilversand und Rollenänderungen testen; erst danach operative Sperre aktivieren. Keine pauschale zweite technische Freigabe.
