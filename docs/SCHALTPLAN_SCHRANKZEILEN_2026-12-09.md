# Schaltplan-Angebot: Schrankkopf und Abschlusszeile

## Verbindliche Anforderung vom 09.12.2026

Quelle: Nutzerscreenshot `grafik(3).webp`, neues Schaltplan-Angebot,
Reiter **SAB-P Kalkulation**, Aktion **Schaltschrank erstellen**.

- Ein Schrankkopf bietet genau zwei Eingaben: **LV-Position** und
  **Schaltschrankname** (bestehendes Feld `description`).
- Die LV-Position ist eine manuelle Referenz des Schrankkopfs. Sie muss auch
  ohne früheres LV-Angebot beim Speichern, Ändern und Kopieren erhalten bleiben.
  Sie erzeugt keine Artikel-/Preiszuordnung und keine automatische NTG-Nummer.
- Tatsächlich bearbeitbare Datenzellen dieser Kalkulation sind hellgrau
  hinterlegt, auch bevor sie angeklickt werden. Die beiden Kopf-Eingaben dürfen
  nicht über gespeicherte optionale Spalteneinstellungen verschwinden.
- **Schaltschrank beenden** ist eine durchgehend graue Strukturzeile ohne
  Eingaben, auch bei Auswahl und Tastaturfokus. Löschen und Verschieben bleiben
  im bearbeitbaren Angebot als Strukturkorrektur möglich.
- Bestehende Angebotsfreigaben sperren weiterhin die gesamte Kalkulation.
  Produktverweise und Mengen vorhandener Schrankköpfe bleiben gespeichert,
  weil sie unter anderem Fertigungs-/Typenschilddaten bestimmen. Das Ausblenden
  in dieser Ansicht setzt keine Werte zurück.

## Umsetzung und Nachweis

### Ergänzung: leere Auswahl beim Zusammenfassen

Die nachgereichten Screenshots `grafik(4).webp` und `grafik(5).webp` zeigen den
Schranknamen **uv 12** im bestätigten Auftrag und eine leere Auswahl im Dialog
**Freigegebene Einzelstücklisten zusammenfassen**. Der Auswahlfilter sucht
technisch freigegebene, noch nicht zusammengefasste Einzelstücklisten des
Auftrags; er sucht weder einen Produktnamen noch das Artikelmerkmal
**Schrank / Gehäuse**.

Der Einstieg muss bei fehlenden Einzelstücklisten auf **Einzelstücklisten
erzeugen / öffnen** verweisen, bei noch nicht freigegebenen Listen auf die
technische Bearbeitung/Freigabe und bei bereits zusammengefassten Listen auf
die bestehenden Stücklisten. Kein automatisches Erzeugen oder Freigeben und
keine Änderung historischer Beschaffungspakete beim Öffnen des Dialogs.

Ausgangsstand: `df7099f2f0f160de96355fb81158ced8bb28d499`,
Modulversion `19.0.5.156.0`, ausschließlich `agent/leitfaden-gesamtstand`.

Umgesetzt in `19.0.5.157.0`: eng begrenzte XML-Ansicht und eigener Listenrenderer
für `sab_calculation_line_ids`, dazu Erhalt der manuellen Schrank-LV-Referenz.
Der Renderer erlaubt am Schrankkopf ausschließlich die beiden vorgesehenen
Eingaben und sperrt Datenzellen der Abschlusszeile. Bestehende Freigabe- und
Feldsperren gelten weiterhin. Die Hinweise vor dem Zusammenfassungsdialog
unterscheiden fehlende, noch nicht freigegebene und bereits zugeordnete Listen;
der Altbestandspfad und die ausdrückliche Auswahl bleiben erhalten.

Kein globaler Renderer-Patch, keine Migration und keine Änderung bestehender
Angebots-, Lager-, Bestell- oder Dokumentdaten. Der Schrankname `uv 12` aus den
Screenshots ist kein Nachweis eines Produkts namens `Uv1`; die Produktkennzeichnung
ist nicht der Filter dieses Stücklistendialogs.

Lokal ausgeführt und bestanden:

- 330 isolierte Python-Tests; 8 Tests der Entwurfsaktualisierung und 32
  Positionsdialogprüfungen.
- 7 neue isolierte Prüfungen des tatsächlichen Renderers, mit nachgebildeten
  Odoo-Frontend-Schnittstellen; kein ausgeführter Browsertest.
- 5 isolierte Fälle der tatsächlichen Positionsaufbereitung: manuelle
  Schrank-LV bei Anlage/Änderung/Leeren und unveränderte Artikel-/Bauteilbehandlung.
- Python-Syntax von 299 Dateien, 139 XML-Dateien, JavaScript-/SCSS-Syntax,
  Manifest-Verweise und `git diff --check` für das gebündelte Paket.

Fünf neue Odoo-Tests prüfen Schrankkopf, Speichern/Kopieren/Freigabeschutz und die
zusammengesetzte Ansicht; fünf weitere prüfen Auswahlführung und ausbleibende
Schreibwirkungen. Diese sowie die bestehenden Schaltplan-/Schrankstücklistentests
werden im Community-Lauf ausdrücklich ausgewählt. Auf einer eigenen, frischen
lokalen Odoo-19-Community-Testdatenbank bestanden alle 219 Zielmethoden mit
0 Fehlern; der Vollständigkeitsprüfer bestätigte die Ausführung aller Methoden.
GitHub Community und echte Odoo.sh-/Browser-Abnahme bleiben getrennte Nachweise;
siehe [Buildstatus](BUILD_STATUS.md).

## Praktische Abnahme auf dem Entwicklungsbuild

1. Neues Schaltplan-Angebot öffnen und **Schaltschrank erstellen** drücken.
2. Nur LV-Position und Name sind Eingaben; beide sind hellgrau. Name eingeben,
   optional LV-Referenz eintragen, speichern und erneut öffnen.
3. Artikel/Bauteile ergänzen: deren normale Eingaben und Berechnungen bleiben
   verfügbar. Schrankkopf-Referenz wird nicht auf einzelne Artikel übertragen.
4. **Schaltschrank beenden** drücken: gesamte Zeile bleibt grau, auch nach Klick,
   Tab, Umschalt+Tab und Zeilenwechsel; keine Werteingabe möglich.
5. Angebot freigeben: sämtliche Eingaben sind gesperrt. Eine neue Revision
   enthält weiterhin den gespeicherten Schranknamen und die LV-Referenz.
6. Einen vorhandenen Schrankkopf mit Produktzuordnung/Menge größer 1 prüfen:
   Werte und vorhandene Fertigungsunterlagen sind unverändert.
7. Auf einem neuen bestätigten Schaltplanauftrag mit Schrank `UV12` vor der
   Stücklistenerzeugung **Freigegebene Einzelstücklisten zusammenfassen** wählen:
   Hinweis auf die Erzeugung, keine neu angelegten Stücklisten.
8. Einzelstücklisten erzeugen, nochmals zusammenfassen: Hinweis nennt die noch
   nicht freigegebene Schrankstückliste. Technik bearbeiten und ausdrücklich
   freigeben; erst danach steht sie in der Auswahl bereit.
9. Schrank ausdrücklich auswählen und zusammenfassen. Ein erneuter Aufruf ohne
   weitere verfügbare Schränke verweist auf die vorhandene Gesamtstückliste.
