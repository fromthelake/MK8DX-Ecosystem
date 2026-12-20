# Tournament Directors: einen Turnierabend leiten

*Dies ist eine maschinelle Übersetzung der [englischen Anleitung](../../TOURNAMENT_DIRECTORS.md); maßgeblich ist die englische Fassung. Korrekturen sind willkommen über das Issue-Formular „Translation correction“.*

[Alle Anleitungen](../../../../README.md#get-started) · [Referenz der Tournament Tools](../../../product/USING_MK8DX_TOURNAMENT_TOOLS.md)

Ein Tournament Director (Turnierleiter) leitet einen Turnierabend auf der Community-Website: Teilnehmer, Konsolen,
Gruppen, Punkte, Finale und der veröffentlichte Bericht. Die Windows-**Tournament Tools** können die Rennergebnisse aus
Aufnahmen oder einer Live-Aufnahme lesen, sodass du nicht jede Platzierung von Hand eintippen musst. Sie sind optional:
Punkte können auch von Hand eingegeben oder aus Excel/CSV importiert werden.

**Ohne Website:** Die Windows-Tournament-Tools in [Abschnitt 3](#3-die-windows-tournament-tools) (Processor,
Analysis und Live) funktionieren für sich allein. Sie schreiben Excel-, CSV- und JSON-Dateien auf deinen PC; Connect ist optional.

Die Erkennung macht nie ein Ergebnis offiziell. Du prüfst jedes Rennen, bevor es zählt, und du entscheidest über die Veröffentlichung.

## 1. Turnierleiterrechte auf der Website deiner Community bekommen

1. Melde dich auf der Website an (siehe [Spieler](PLAYERS.md)).
2. Wähle auf der Seite **Turniere** die Option **Anfrage zum Ausrichten**. Ein Administrator nimmt die Anfrage an oder lehnt sie ab.
   Administratoren und, nach der Freigabe, Turnierleiter sehen diese Schaltfläche nicht: Sie sehen **Neues Turnier erstellen**
   auf derselben Seite (in der Leiste **Rennleitung**) und starten den Abend von dort.
3. Um erkannte Rennen aus den Windows-Tools an die Website zu senden, gewährt ein Administrator deinem angemeldeten
   Spieler außerdem Zugriff unter **Verwaltung → Turniere → Turnierleiter**. Das gibt Turnierzugriff,
   keine allgemeine Verwaltung.

## 2. Den Abend auf der Website leiten

Öffne das Turnier über **Turniere** (Administratoren erreichen es auch unter **Verwaltung → Turniere**).
Der Abend ist eine Folge von Schritten; die Seite zeigt, wo du gerade bist:

| Schritt | Was du tust |
| --- | --- |
| 0 | Den Turnierleiter wählen |
| 1 | Das Turnier starten |
| 2 | Die Teilnehmer auswählen, markieren, wer anwesend ist und welche Switches sie mitbringen (die Häkchen **NS1**/**NS2** neben jedem Namen) |
| 3-4 | Die Aufteilung der Qualifikation erstellen und exportieren (Gruppen und Sitzplätze) |
| 5 | Die Punkte der Qualifikation eingeben: von Hand, aus einer Excel/CSV-Datei oder aus **Eingehende Ergebnisse** |
| 6 | Die Ergebnisse der Qualifikation exportieren |
| 7-8 | Die Finalgruppen prüfen und exportieren |
| 9 | Die Punkte der Finalgruppen eingeben; ein Import arbeitet pro Gruppe und lehnt eine Gruppe ab, solange ein Name noch nicht zugeordnet ist |
| 10 | Abschließen und teilen: Endtabelle, Bericht und der WordPress-Export |

Schritt 2 geht nur weiter, wenn es genug Switches gibt: Jede Switch bietet zwei Spielern Platz, also braucht der Abend
mindestens die Hälfte der anwesenden Teilnehmer, aufgerundet, in abgehakten Switches (9 anwesende Spieler brauchen 5). Das
Bereitschaftsfeld unter der Liste zeigt, wie viele fehlen; hake die Switches ab, die die Leute mitbringen, oder verschiebe
Teilnehmer nach **Warteliste** oder **Abwesend**.

Für Rennen, die aus den Tournament Tools kamen: Öffne **Eingehende Ergebnisse** für die Gruppe, ordne jeden erkannten
Namen dem richtigen Spieler zu, prüfe die Strecke und die Platzierungen im Ziel und wähle **Bestätigen**. Eine vorläufige
Live-Tabelle ist kein offizielles Ergebnis. Du kannst auch eine Ergebnisdatei direkt importieren, mit **Offline-Ausweichlösung:
eine gespeicherte Live-/Processor-Ergebnisdatei importieren** innerhalb einer Gruppe oder mit **Verwaltung → Turniere → Kanonische Rennergebnisse importieren**.

Veröffentlichung und Community-Wertung sind getrennte Entscheidungen im letzten Schritt.

In CSV- und Excel-Exporten bleibt ein Name, der mit `=`, `+`, `-` oder `@` beginnt, Text, wenn du die Datei in einem
Tabellenprogramm öffnest; in einer CSV bekommt er dafür einen führenden Apostroph, den die Importe der Website und der
Tools wieder entfernen.

## 3. Die Windows-Tournament-Tools

### Voraussetzungen

- Windows auf x86-64 (getestet unter Windows 11) und mehrere GB freier Speicher. Das ZIP ist etwa 450 MB groß und entpackt etwa 1,3 GB; das
  Installationsprogramm braucht einmal Internet, um Python 3.12 und öffentliche Pakete herunterzuladen (mehr mit GPU/CUDA); alle OCR-Modelle
  sind enthalten. Nach der Installation funktioniert die Verarbeitung offline. Eine NVIDIA-Karte
  beschleunigt nur den OCR-Schritt; der erste Scan einer Aufnahme läuft immer auf der CPU (siehe
  [which steps use the graphics card](../../../product/USING_MK8DX_TOURNAMENT_TOOLS.md#which-steps-use-the-graphics-card)).
- Für die Live-Aufnahme: eine Capture-Karte mit einem funktionierenden Windows-Treiber (DirectShow). Für Aufnahmen: nichts weiter.
- Optional, zum Senden von Ergebnissen: die Website-Adresse und Zugriff als Turnierbetreiber (Schritt 1).

### Installieren

1. Lade auf der Seite [GitHub Releases](https://github.com/fromthelake/MK8DX-Ecosystem/releases) des Projekts (die
   Release-Pakete hängen an jedem Release) `tournament-tools-….zip` und `SHA256SUMS.txt` herunter. Mit einem Klon
   kannst du es stattdessen selbst bauen ([Die Tools selbst bauen](#die-tools-selbst-bauen)). In PowerShell:
   `Get-FileHash '.\tournament-tools-<version>.zip' -Algorithm SHA256`, und vergleiche den ganzen Wert.
2. Entpacke das vollständige ZIP in einen beschreibbaren Ordner (nicht `Program Files`). Lass `runtime-assets\` neben den
   Startdateien.
3. Doppelklicke auf `Install-MK8DX-TournamentTools.cmd` und warte auf `SUCCESS`. Es wählt für diesen Computer selbst
   NVIDIA CUDA oder CPU-PyTorch. Wenn es fehlschlägt, lies `install.log` im Paketordner.

Das Installationsprogramm schreibt diese Startdateien:

| Startdatei | Verwendung |
| --- | --- |
| `TournamentProcessor.cmd` | Ziehe eine `.mp4`- oder `.mkv`-Aufnahme darauf. Es schreibt einen Sitzungsordner neben das Video (`<name>_TournamentSession\Output_Results\`) mit Excel, CSV und `<name>_TournamentRaceResultsV1.json`. |
| `TournamentAnalysis.cmd` | Ein Fenster für dieselbe Analyse aufgezeichneter Videos, mit mehreren Videos oder einem Ordner pro Turnier ([unten](#aufnahmen-nachträglich-analysieren)). |
| `TournamentLive.cmd` | Live-Aufnahme während des Abends oder ein Video abspielen: **Videodatei hinzufügen** (oder füge ein Aufnahmegerät hinzu), **Alle starten**, prüfe **Bestätigter Stand**, dann **Exporte öffnen**. Zum Abliefern des Laufs siehe [Tournament Live zur Website](#tournament-live-zur-website). |
| `TournamentConnect.cmd` | Optionale Verbindung zur Website (unten). |
| `TournamentLiveCli.cmd` | Diagnose: Geräteerkennung, Wiedergabe- und Ergebnisbefehle. Kein Ersatz für das Live-Fenster. |

`TournamentTools.config.cmd` enthält lokale Pfade und Spracheinstellungen. Behalte sie, den Sitzungsordner `TournamentLive\`
und deine Ausgabeordner, wenn du ein neueres Paket installierst.

**Spielernamen in anderen Schriften.** Tournament Live und Tournament Analysis lesen Spielernamen außer im
lateinischen Alphabet auch in Kyrillisch, Japanisch, Koreanisch und Chinesisch. Dafür sind fünf zusätzliche
Texterkenner nötig, zusammen etwa 1 GB Speicher (auf der Grafikkarte, wenn es eine gibt). Wenn in deiner
Community niemand diese Schriften nutzt, schalte es aus und spare diesen Speicher: Entferne den Haken bei
**Spielernamen in nicht-lateinischen Schriften lesen** unter **Erkennung** in Tournament Live oder bei **Analyse
starten** im Fenster Tournament Analysis, oder setze `MK8DX_NAME_SCRIPTS=off` in `TournamentTools.config.cmd`
(das gilt auch für `TournamentProcessor.cmd`). Lateinische Namen werden in beiden Fällen gleich gelesen.
Standardmäßig ist es eingeschaltet.

### Aufnahmen nachträglich analysieren

Nutze Tournament Live, wenn du den Abend aufnimmst, während er stattfindet. Wenn der Abend ohne es lief und du nur
Aufnahmen hast, analysiere sie nachträglich mit dem Fenster **Tournament Analysis**:

1. Doppelklicke auf `TournamentAnalysis.cmd` im Paketordner.
2. **① Aufnahmen wählen**: **Videos hinzufügen...** wählt eine oder mehrere Aufnahmen (`.mp4`, `.mkv`, `.mov`, `.avi`,
   `.ts`); **Ordner hinzufügen...** fügt einen Ordner hinzu, der die Aufnahmen eines Turniers enthält.
3. **② Videos wählen**: Alles, was du hinzugefügt hast, ist abgehakt; entferne das Häkchen bei dem, was nicht analysiert werden soll (**Alle**, **Keine**,
   **Leeren**).
4. **③ Analyse starten**: Prüfe die **Sitzungs-ID** (aus dem ersten Namen und dem Datum ausgefüllt; sie wird
   bei jedem Rennen gespeichert) und den **Ergebnisordner** (standardmäßig `<first name>_TournamentSession` neben der ersten
   Aufnahme) und wähle dann **ANALYSE STARTEN**. Das Fenster führt dieselbe Verarbeitung aus wie `TournamentProcessor.cmd`;
   das Aktivitätsprotokoll zeigt seine farbige Ausgabe, das Startlicht wird bernsteinfarben, und **Abbrechen** beendet sie. Aufnahmen
   werden in `Input_Videos\` des Ergebnisordners verknüpft oder kopiert, wenn sie auf einem anderen Laufwerk liegen.
5. **🏁 Ergebnisse**: Wenn dort **Beendet** steht, **Neueste Excel-Datei öffnen** oder **Ergebnisordner öffnen**: `Output_Results\`
   enthält die Excel-Arbeitsmappe, die CSV und `*_TournamentRaceResultsV1.json`. Prüfe die Rennen und importiere dann die JSON
   auf der Website wie oben beschrieben.

Die Texte folgen der Windows-Sprache (Englisch oder Niederländisch); `MK8DX_TOURNAMENT_LANGUAGE` in
`TournamentTools.config.cmd` überschreibt sie. Um ein anderes Bild im Banner zu zeigen, setze `MK8DX_ANALYSIS_BACKGROUND`
in `TournamentTools.config.cmd` auf diese Datei. Aus einem Klon öffnet `python -m tournament_processor.gui` dasselbe Fenster, wenn der
Tournament Processor und seine Erkennungs-Assets installiert sind; es braucht PySide6 (das `gui`-Extra des Processors) und
öffnet sonst, oder mit `--classic-gui`, ein einfacheres Tkinter-Fenster.

### Die Live-Anzeigetafel für Publikum und OBS

**Live-Anzeigetafel öffnen** (eine Gruppe nach der anderen) und **Feste Anzeigetafel mit allen Feeds öffnen** in Tournament Live
öffnen das Dashboard für das Publikum; füge dieselbe URL als OBS-Browserquelle hinzu. Drei Anzeigeeinstellungen liegen unter
dem kleinen Zahnrad unten rechts (es erscheint, wenn du die Maus bewegst; OBS zeigt es nicht):

- **Sprache**: die eigenen Texte des Dashboards (Überschriften, Bildunterschriften, Status, dieses Panel) in einer der 15
  Sprachen des Spiels. *Browsersprache* (Standard) folgt dem Browser und fällt auf Englisch zurück. Streckennamen und die
  Konsolensprache, die Tournament Live liest, sind davon getrennt.
- **Anzeigetafel**: *Automatisch* (Standard) wechselt nach jedem Rennen zwischen dem letzten Rennergebnis und der
  Gesamtwertung. *Nur Gesamtwertung* hält die Gesamtwertung im Bild; sie enthält nur bestätigte Rennen, und die
  Bildunterschrift sagt, bis zu welchem Rennen, zum Beispiel *nach Rennen 7 von 12 · Rennen 8 wartet auf Bestätigung*.
- **Streckennamen**: *Englisch + Niederländisch* (Standard) oder eine der 15 Sprachen des Spiels, nur für Strecken- und
  Cupnamen. Es ändert nicht, welche Konsolensprache Tournament Live liest.

Der Browser merkt sich die Auswahl. Für OBS gibst du sie in der URL an: `?lang=de` (Texte des Dashboards),
`?scoreboard=overall`, `?trackLang=ja` (oder eine vollständige Locale wie `zh-TW`, `es-419`), zusammen zum Beispiel
`http://127.0.0.1:8800/?view=grid&lang=ja&scoreboard=overall&trackLang=ja`. `?controls=0` blendet das Zahnrad auch in
einem gewöhnlichen Browser aus.

### Mit der Website verbinden (optional)

In PowerShell, im Paketordner:

```powershell
.\TournamentConnect.cmd sign-in                           # asks for the website address once, then browser sign-in
.\TournamentConnect.cmd server                            # shows the address
.\TournamentConnect.cmd server https://www.example.org    # changes it (asks for confirmation)
.\TournamentConnect.cmd tournaments                       # lists the nights you may deliver to
.\TournamentConnect.cmd target                            # night and group for Tournament Live's live feed (clear-target)
.\TournamentConnect.cmd send <name>_TournamentRaceResultsV1.json   # asks which night, then uploads
.\TournamentConnect.cmd sign-out                          # ends this PC's session on the website, then forgets it here
.\TournamentConnect.cmd sign-out --this-pc-only           # forgets it on this PC only; the website session stays valid
```

Nutze `http://127.0.0.1:<port>` (oder `http://localhost:<port>`) nur, wenn die Website auf demselben Windows-Computer
läuft, wie bei A1 und A3: Einfaches HTTP wird für diese Adressen auf diesem PC akzeptiert und für nichts sonst; jede andere
Adresse braucht ihre vertrauenswürdige HTTPS-Adresse. Ohne Terminal (zum Beispiel aus einem Skript) fragt `sign-in` nicht:
Setze die Adresse zuerst mit `TournamentConnect.cmd server <address>`. Uploads, die auf einen Server warten, bleiben bei
diesem Server. Ein abgeliefertes Rennen landet in **Eingehende Ergebnisse**; es wird nie automatisch veröffentlicht.

Die Anmeldung öffnet den Browser nur auf der Adresse, die du gewählt hast: TournamentConnect und Tournament Live
zeigen diese Adresse zusammen mit dem Code und lehnen einen Anmeldelink ab, der woandershin zeigt. Bestätige nur, wenn
der Browser dieselbe Adresse und denselben Code zeigt. `sign-out` beendet die Sitzung dieses PCs auf der Website und
entfernt sie danach hier; es meldet *Signed out* erst, wenn die Website bestätigt, dass die Sitzung nicht mehr
funktioniert. Andere Geräte bleiben angemeldet. Ist die Website nicht erreichbar, bleibt die Anmeldung auf diesem PC:
Versuche es später erneut, oder nutze `sign-out --this-pc-only` und beende die Sitzung mit **Auf allen Geräten
abmelden** im Kontomenü der Website (bestätige mit **Überall abmelden**; das meldet jedes Gerät des Kontos ab). In
Tournament Live macht **Abmelden** dasselbe wie `sign-out`; **Offline arbeiten** vergisst die Verbindung nur auf
diesem PC und sagt das auch.

### Tournament Live zur Website

1. Wähle in Tournament Live **Mit Tournament Manager verbinden** (später **Turnier wechseln**), schließe die Anmeldung im
   Browser ab und wähle den Abend in **Turnier wählen**. Diese Wahl ist nur ein Vorschlag; du kannst sie vor
   oder nach dem Lauf treffen.
2. Starte die Feeds (**Videodatei hinzufügen** oder eine Capture-Karte, dann **Alle starten**). Tournament Live fügt eine
   Capture-Karte, die es sich gemerkt hat, womöglich selbst hinzu, als zusätzliche Quelle in Gruppe 1. Liegt auch ein Video
   in Group 1, stoppt **Alle starten** mit *Ordne jeden Feed genau einer anderen Gruppe des aktuellen Schritts zu, bevor du START drückst*: Wähle die zusätzliche Quelle aus und wähle **Auswahl entfernen**, oder gib ihr eine eigene Gruppe, und starte erneut.
3. Öffne auf der Website den Abend, gehe zu Schritt 5 (Schritt 9 für die Finalgruppen) und suche den Lauf unter **Verfügbare Tournament-Live-Aufnahmen**.
   Wähle seine Gruppe in **Mit Gruppe verknüpfen** und dann **Geprüfte Aufnahme verknüpfen**. Die Rennen warten als ausstehende
   Belege, bis du sie annimmst.

### Aufnahme-Delegationen und einen Feed zurückziehen

Ein Roster-Abgleich öffnet die öffentliche Live-Ansicht nie von selbst. Ein Tournament-Live-Feed wird nur öffentlich,
wenn du (oder ein Administrator) ihn bestätigst oder wenn er von einem Konto kommt, an das du die Live-Aufnahme für
diesen Abend delegiert hast. Bis dahin zeigt die Website beim Lauf *Wartet auf den Turnierleiter*, und Tournament Live
meldet, dass es auf den Turnierleiter wartet.

- **Delegieren:** Wähle in Schritt 5 (Schritt 9 für die Finalgruppen) unter **Live-Aufnahme-Delegationen** das Konto
  des Aufnahme-Operators und **Gültig für** (standardmäßig 12 Stunden, höchstens 7 Tage), dann **Live-Aufnahme
  delegieren**. Ein wartender Lauf bietet auch **Live-Aufnahme an … delegieren (12 Stunden)**. Ein Konto erscheint
  dort, sobald sein Tournament Live mit dem Abend verbunden ist und **START** gedrückt hat. Das nächste Rennen, dessen
  Namen zur Gruppenliste passen, öffnet dann die öffentliche Ansicht.
- **Widerrufen:** Wähle **Widerrufen** neben der Delegation. Die Feeds dieses Kontos verschwinden sofort aus der
  öffentlichen Ansicht; ihre Rennen bleiben zur Prüfung.
- **Feed zurückziehen:** Wähle bei einem öffentlichen Lauf **Diesen Live-Feed zurückziehen** und klicke zur Bestätigung
  erneut. Die Rennen bleiben; nur du kannst ihn mit **Live-Zuordnung manuell bestätigen** wieder öffnen, ein
  Roster-Abgleich nicht.

### Später verbinden

Ein ohne Verbindung verarbeiteter Abend ist auf deinem PC vollständig: `Output_Results\` enthält die Excel-Arbeitsmappe, die CSV
und `*_TournamentRaceResultsV1.json`. Auch Tournament Live ohne Verbindung schreibt seine Excel-Arbeitsmappe: wenn du
die Feeds stoppst, wenn die Analyse fertig ist oder wenn du das Fenster schließt, während noch Feeds laufen (es stoppt sie
zuerst). Die Dateien bleiben in `Live_Output\exports` (**Exporte öffnen**), nachdem du es geschlossen hast. Wird Live beendet, bevor
die Feeds stoppen, fehlt diese letzte Arbeitsmappe; die Aufnahmen bleiben, und Tournament Analysis oder der Processor
erstellen daraus dieselbe Arbeitsmappe. Danach wird nichts von selbst gesendet; bring es auf einem dieser Wege zur
Website:

- In der Gruppe auf der Website: **Offline-Ausweichlösung: eine gespeicherte Live-/Processor-Ergebnisdatei importieren** mit der JSON
  oder der Excel-Import der Gruppe. Jeder erkannte Name muss zuerst einem Spieler zugeordnet sein; ein Import lehnt eine Gruppe ab,
  solange ein Name nicht zugeordnet ist.
- Ein Administrator: **Verwaltung → Turniere → Kanonische Rennergebnisse importieren**. Importierte Rennen bleiben privat,
  bis sie veröffentlicht werden.
- Mit TournamentConnect: `.\TournamentConnect.cmd sign-in`, dann
  `.\TournamentConnect.cmd send <name>_TournamentRaceResultsV1.json`. Es fragt nach dem Abend, der Gruppe und der
  ersten Rennnummer; die Rennen kommen in **Eingehende Ergebnisse** an. Ist die Website nicht erreichbar, bleibt die Datei,
  wo sie ist; sende sie später erneut.
- In Tournament Live: Wählst du den Abend mit **Mit Tournament Manager verbinden**, nachdem eine Sitzung beendet ist, wird
  diese beendete Sitzung dem Abend angeboten. Uploads, die fehlschlugen, während Live verbunden war, werden aufbewahrt und erneut gesendet,
  automatisch oder mit **Upload erneut versuchen**, nur für dasselbe angemeldete Konto. Eine mit **Offline arbeiten** ausgeführte Sitzung
  wird nicht für den Upload aufbewahrt; nutze für ihre Datei einen der Wege oben.

Die Anmeldung bringt zwei Dinge: die Liste der Abende, an die du abliefern darfst, und den Live-Feed während des Abends (`target`),
der jedes Rennen an die gewählte Gruppe sendet, sobald Tournament Live es erkennt. So oder so zählt ein Rennen erst, nachdem
du es in **Eingehende Ergebnisse** bestätigt hast.

### Prüfen, was gelesen wurde

Die OCR kann einen Namen, eine Platzierung oder eine Gesamtpunktzahl falsch lesen. Vergleiche jedes Rennen mit dem
Bildschirm oder der Aufnahme, bevor du es bestätigst. Ein Rennen, das Tournament Live markiert hat (zum Beispiel eine
Gesamtpunktzahl, die nicht aufgeht), sagt das auf seiner Karte unter **Eingehende Ergebnisse**. Dort kannst du jeden
erkannten Namen und jede Gesamtpunktzahl vor dem Rennen korrigieren; die Website berechnet dann die Gesamtpunktzahl
nach dem Rennen und den Rang aus den Rennpunkten neu, und die API prüft diese Summe beim Bestätigen erneut (siehe
[Tournament Live on a local laptop](../../../product/README_TOURNAMENT_LIVE_LAPTOP.md)).

Ohne gewählte Sprache erkennen die Tools die Sprache jeder Konsole selbst, am Rennzähler zu Beginn jedes Rennens
("1st Race", "Race 1", "Rennen 1", ...): Sobald zwei Zähler dieselbe Sprache zeigen, werden Streckennamen nur noch in
dieser Sprache gelesen. In Tournament Live kannst du die Sprache weiterhin pro Konsole wählen; eine gewählte Sprache
wird wie gewählt verwendet. Eine nicht erkannte Strecke bleibt `UNKNOWN` in der Arbeitsmappe, und die übrigen Rennen
werden wie gewohnt exportiert; die Ergebnisdatei lässt dieses Rennen aus, trage die Strecke also vor dem Import in
der Arbeitsmappe ein.

Die Tools lesen das Spiel in seinen 15 Konsolensprachen. Tournament Live hat mit dem Paket v0.2.2 einen physischen
1×-Abnahmelauf bestanden: Drei Quell-PCs spielten aufgezeichnete Qualifikationsvideos in ihre eigenen Capture-Karten ab
([issue #137](https://github.com/fromthelake/MK8DX-Ecosystem/issues/137)). Eine Videowiedergabe ohne Capture-Karte
testet den Aufnahmeweg nicht.

## Ein Turnier zu löschen oder zu entfernen verlangt einen E-Mail-Link

Einen Entwurf zu löschen oder ein Turnier zu entfernen, auf der Website oder in der Android-App, verlangt zuerst eine
neue Bestätigung. Das Fenster **Mit einem neuen E-Mail-Link bestätigen** erklärt, warum; **Link senden** schickt einen
einmaligen Link an die eigene Adresse deines Kontos. Der Link funktioniert einmal, 10 Minuten lang. Öffne ihn auf
einem beliebigen Gerät und tippe auf **Diese Aktion bestätigen**; das Löschen geht dann von selbst weiter. Die
Bestätigung gilt 10 Minuten und nur für diesen Browser oder diese App. Das Durchführen des Abends (Teilnehmer,
Gruppen, Punkte, Abschließen) verlangt sie nie, und eine Offline-Installation zu Hause oder im Verein ohne E-Mail
fragt gar nicht danach. Keine E-Mail? Sieh im Spam-Ordner nach und sende einen neuen Link; funktioniert die E-Mail der
Community nicht, kann die Person, die den Server betreibt, den Link stattdessen dort ausstellen (siehe
[Operations](../../../OPERATIONS.md#when-e-mail-fails-confirm-a-dangerous-action-from-the-server)).

## Die Tools selbst bauen

`python tooling/tournament/build_windows_package.py --output <new folder> --version local` aus einem Klon baut
dasselbe Paket; siehe [Client builds](../../../CLIENT_BUILDS.md).
