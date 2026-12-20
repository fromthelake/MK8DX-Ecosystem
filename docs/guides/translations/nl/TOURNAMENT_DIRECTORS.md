# Tournament Directors: een avond leiden

*Nederlandse versie van de [Engelse handleiding](../../TOURNAMENT_DIRECTORS.md); bij details is de Engelse versie leidend.*

[Alle handleidingen](../../../../README.md#get-started) · [Naslag Tournament Tools](../../../product/USING_MK8DX_TOURNAMENT_TOOLS.md)

Een Tournament Director leidt een toernooiavond op de communitywebsite: deelnemers, consoles, groepen, scores,
finales en het gepubliceerde verslag. De Windows-**Tournament Tools** kunnen de race-uitslagen uit opnames of
live capture lezen, zodat je niet elke plaats met de hand hoeft in te typen. Ze zijn optioneel: scores kun je ook
met de hand invoeren of uit Excel/CSV importeren.

**Zonder website:** de Windows Tournament Tools in [hoofdstuk 3](#3-de-windows-tournament-tools) (Processor,
Analysis en Live) werken op zichzelf. Ze schrijven Excel-, CSV- en JSON-bestanden op je pc; Connect is optioneel.

Herkenning maakt een uitslag nooit officieel. Jij controleert elke race voordat hij telt, en jij beslist over
publicatie.

## 1. Directorrechten krijgen op de website van je community

1. Meld je aan op de website (zie [Spelers](PLAYERS.md)).
2. Kies op de pagina **Toernooien** **Verzoek om te hosten**. Een beheerder keurt het verzoek goed of af.
   Beheerders, en Directors na goedkeuring, zien die knop niet: zij zien op dezelfde pagina **Nieuw toernooi
   maken** (in de balk **Wedstrijdleiding**) en beginnen de avond daar.
3. Om herkende races vanuit de Windows-tools naar de website te sturen, geeft een beheerder je aangemelde speler
   ook toegang onder **Beheer → Toernooien → Directeuren**. Dat geeft toegang tot toernooien, geen algemeen
   beheer.

## 2. De avond leiden op de website

Open het toernooi via **Toernooien** (beheerders vinden het ook onder **Beheer → Toernooien**). De avond is een
reeks stappen; de pagina laat zien waar je bent:

| Stap | Wat je doet |
| --- | --- |
| 0 | Kies de Director |
| 1 | Start het toernooi |
| 2 | Kies de deelnemers, markeer wie aanwezig is en welke Switches zij meenemen (de vinkjes **NS1**/**NS2** naast elke naam) |
| 3-4 | Maak en exporteer de indeling van de voorronde (groepen en plaatsen) |
| 5 | Voer de scores van de voorronde in: met de hand, uit een Excel/CSV-bestand of uit **Binnenkomende uitslagen** |
| 6 | Exporteer de uitslagen van de voorronde |
| 7-8 | Controleer en exporteer de finalegroepen |
| 9 | Voer de scores van de finalegroepen in; een import werkt per groep en weigert een groep zolang er nog een naam niet gekoppeld is |
| 10 | Afronden en delen: eindstand, verslag en de WordPress-export |

Stap 2 gaat pas verder als er genoeg Switches zijn: op elke Switch spelen twee spelers, dus de avond heeft
minstens de helft van de Aanwezige deelnemers, naar boven afgerond, aan aangevinkte Switches nodig (9 Aanwezigen
hebben er 5 nodig). Het overzicht onder de lijst toont hoeveel er ontbreken; vink de Switches aan die mensen
meenemen, of zet deelnemers op Wachtlijst of Afwezig.

Voor races die uit de Tournament Tools komen: open **Binnenkomende uitslagen** bij de groep, koppel elke
herkende naam aan de juiste speler, controleer het circuit en de finishplaatsen en bevestig de feed van de groep.
Een voorlopige live stand is geen officiële uitslag. Je kunt een uitslagbestand ook rechtstreeks importeren met
**Offline terugval: opgeslagen Live-/Processor-uitslagbestand importeren** binnen een groep, of via
**Beheer → Toernooien → Canonieke race-uitslagen importeren**.

Publicatie en de communityrating zijn aparte beslissingen in de laatste stap.

In CSV- en Excel-exports blijft een naam die begint met `=`, `+`, `-` of `@` tekst als je het bestand in een
spreadsheetprogramma opent; in een CSV krijgt zo'n naam daarvoor één apostrof vooraan, die de imports van de website
en de tools weer weghalen.

## 3. De Windows Tournament Tools

### Vereisten

- Windows op x86-64 (getest op Windows 11) en enkele GB vrije ruimte. De ZIP is ongeveer 450 MB en uitgepakt
  ongeveer 1,3 GB; de installer heeft één keer internet nodig om Python 3.12 en openbare pakketten te downloaden
  (meer met GPU/CUDA); alle OCR-modellen zitten erbij. Daarna werkt verwerken offline. Een NVIDIA-kaart versnelt
  alleen de OCR-stap; de eerste scan van een opname draait altijd op de processor (zie
  [welke stappen de videokaart gebruiken](../../../product/USING_MK8DX_TOURNAMENT_TOOLS.md#which-steps-use-the-graphics-card)).
- Voor live capture: een capturekaart met een werkende Windows-driver (DirectShow). Voor opnames: niets extra.
- Optioneel, om uitslagen te versturen: het websiteadres en Directortoegang (stap 1).

### Installeren

1. Download van de [GitHub Releases](https://github.com/fromthelake/MK8DX-Ecosystem/releases)-pagina van het
   project (bij elke release horen de releasepakketten) `tournament-tools-….zip` en `SHA256SUMS.txt`. Met een
   kloon kun je het ook zelf bouwen ([Zelf de tools bouwen](#zelf-de-tools-bouwen)). In PowerShell:
   `Get-FileHash '.\tournament-tools-<version>.zip' -Algorithm SHA256`, en vergelijk de hele waarde.
2. Pak de complete ZIP uit in een map waarin je mag schrijven (niet `Program Files`). Houd `runtime-assets\`
   naast de starters.
3. Dubbelklik `Install-MK8DX-TournamentTools.cmd` en wacht op `SUCCESS`. Hij kiest zelf NVIDIA CUDA of CPU-PyTorch
   voor deze computer. Mislukt het, lees dan `install.log` in de pakketmap.

De installer maakt deze starters:

| Starter | Gebruik |
| --- | --- |
| `TournamentProcessor.cmd` | Sleep er een `.mp4`- of `.mkv`-opname op. Hij schrijft naast de video een sessiemap (`<name>_TournamentSession\Output_Results\`) met Excel, CSV en `<name>_TournamentRaceResultsV1.json`. |
| `TournamentAnalysis.cmd` | Een venster voor dezelfde analyse van opgenomen video's, met meerdere video's of een map per toernooi ([hieronder](#opnames-achteraf-analyseren)). |
| `TournamentLive.cmd` | Live capture tijdens de avond, of een video afspelen: **Videobestand toevoegen** (of voeg een opnameapparaat toe), **Alles starten**, controleer **Bevestigde stand** en kies daarna **Exports openen**. Afleveren aan de website: zie [Tournament Live naar de website](#tournament-live-naar-de-website). |
| `TournamentConnect.cmd` | Optionele verbinding met de website (hieronder). |
| `TournamentLiveCli.cmd` | Diagnose: apparaten zoeken, replay en uitslagopdrachten. Geen vervanging voor het livevenster. |

`TournamentTools.config.cmd` bevat lokale paden en taalvoorkeuren. Bewaar dat bestand, de sessiemap
`TournamentLive\` en je uitvoermappen als je een nieuwer pakket installeert.

**Spelersnamen in andere schriften.** Tournament Live en Tournament Analysis lezen spelersnamen behalve in het
Latijnse alfabet ook in het Cyrillisch, Japans, Koreaans en Chinees. Daarvoor zijn vijf extra tekstlezers nodig,
samen ongeveer 1 GB geheugen (op de videokaart als die er is). Gebruikt niemand in je community die schriften,
zet het dan uit om dat geheugen te besparen: vink **Spelersnamen in niet-Latijnse schriften lezen** uit onder
**Herkenning** in Tournament Live of bij **De analyse starten** in het venster Tournament Analysis, of zet
`MK8DX_NAME_SCRIPTS=off` in `TournamentTools.config.cmd` (dat geldt ook voor `TournamentProcessor.cmd`).
Latijnse namen worden hoe dan ook hetzelfde gelezen. Standaard staat het aan.

### Opnames achteraf analyseren

Gebruik Tournament Live als je de avond vastlegt terwijl hij bezig is. Liep de avond zonder Live en heb je alleen
opnames, analyseer ze dan achteraf met het venster **Tournament Analysis**:

1. Dubbelklik `TournamentAnalysis.cmd` in de pakketmap.
2. **① Opnames kiezen**: **Video's toevoegen...** kiest een of meer opnames (`.mp4`, `.mkv`, `.mov`, `.avi`,
   `.ts`); **Map toevoegen...** voegt een map toe met de opnames van één toernooi.
3. **② Video's kiezen**: alles wat je toevoegde staat aangevinkt; vink uit wat niet geanalyseerd moet worden
   (**Alles**, **Geen**, **Leegmaken**).
4. **③ De analyse starten**: controleer de **Sessie-id** (ingevuld uit de eerste naam en de datum; hij wordt bij
   elke race bewaard) en de **Uitslagenmap** (standaard `<first name>_TournamentSession` naast de eerste opname)
   en kies daarna **ANALYSE STARTEN**. Het venster voert dezelfde verwerking uit als `TournamentProcessor.cmd`;
   het activiteitenlog toont de gekleurde uitvoer, het startlicht wordt oranje en **Annuleren** stopt het.
   Opnames worden gekoppeld in `Input_Videos\` van de uitslagenmap, of gekopieerd als ze op een andere schijf
   staan.
5. **🏁 Uitslagen**: zodra er **Klaar** staat, kies **Laatste Excel openen** of **Uitslagenmap openen**:
   `Output_Results\` bevat de Excel-werkmap, de CSV en `*_TournamentRaceResultsV1.json`. Controleer de races en
   importeer daarna de JSON op de website zoals hierboven beschreven.

De teksten volgen de taal van Windows (Engels of Nederlands); `MK8DX_TOURNAMENT_LANGUAGE` in
`TournamentTools.config.cmd` overschrijft dat. Wil je een andere afbeelding in de banner, zet dan
`MK8DX_ANALYSIS_BACKGROUND` in `TournamentTools.config.cmd` op dat bestand. Vanuit een kloon opent
`python -m tournament_processor.gui` hetzelfde venster als de Tournament Processor en zijn herkenningsbestanden
geïnstalleerd zijn; het heeft PySide6 nodig (de `gui`-extra van de processor) en opent anders, of met
`--classic-gui`, een eenvoudiger Tkinter-venster.

### Het live scorebord voor publiek en OBS

**Live scorebord openen** (één groep tegelijk) en **Vast scorebord met alle feeds openen** in Tournament Live
openen het scorebord voor het publiek; voeg dezelfde URL toe als OBS-browserbron. Drie weergave-instellingen
staan onder het kleine tandwiel rechtsonder (het verschijnt als je de muis beweegt; OBS toont het niet):

- **Taal**: de eigen teksten van het scorebord (koppen, onderschriften, status, dit paneel) in een van de 15 talen
  van het spel. *Browsertaal* (standaard) volgt de browser en valt terug op Engels. Baannamen en de consoletaal die
  Tournament Live leest staan daar los van.
- **Scorebord**: *Automatisch* (standaard) wisselt na elke race tussen de uitslag van de laatste race en de
  totaalstand. *Alleen totaalstand* houdt de totaalstand in beeld; die bevat alleen bevestigde races en het
  onderschrift zegt tot en met welke race, bijvoorbeeld *na race 7 van 12 · race 8 wacht op bevestiging*.
- **Baannamen**: *Engels + Nederlands* (standaard) of een van de 15 talen van het spel, alleen voor baan- en
  cupnamen. Het verandert niet in welke consoletaal Tournament Live leest.

De browser onthoudt de keuze. Voor OBS zet je hem in de URL: `?lang=nl` (teksten van het scorebord),
`?scoreboard=overall`, `?trackLang=ja` (of een volledige locale zoals `zh-TW`, `es-419`), samen bijvoorbeeld
`http://127.0.0.1:8800/?view=grid&lang=ja&scoreboard=overall&trackLang=ja`. `?controls=0` verbergt het tandwiel ook
in een gewone browser.

### Verbinden met de website (optioneel)

In PowerShell, in de pakketmap:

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

Gebruik `http://127.0.0.1:<port>` (of `http://localhost:<port>`) alleen als de website op dezelfde
Windows-computer draait, zoals bij A1 en A3: gewoon HTTP wordt alleen voor deze adressen op deze pc geaccepteerd;
elk ander adres heeft zijn vertrouwde HTTPS-adres nodig. Zonder terminal (bijvoorbeeld vanuit een script) vraagt
`sign-in` niets: stel het adres dan eerst in met `TournamentConnect.cmd server <adres>`. Uploads die op een server
wachten, blijven bij die server. Een afgeleverde race komt in **Binnenkomende uitslagen** terecht; hij wordt nooit
automatisch gepubliceerd.

Aanmelden opent de browser alleen op het adres dat je hebt gekozen: TournamentConnect en Tournament Live tonen dat
adres bij de code en weigeren een aanmeldlink die ergens anders naartoe wijst. Keur alleen goed als de browser
hetzelfde adres en dezelfde code toont. `sign-out` beëindigt de sessie van deze pc op de website en verwijdert haar
daarna hier; het meldt *Signed out* pas als de website bevestigt dat de sessie niet meer werkt. Andere apparaten
blijven aangemeld. Is de website niet bereikbaar, dan blijft de aanmelding op deze pc staan: probeer het later
opnieuw, of gebruik `sign-out --this-pc-only` en beëindig de sessie met **Op alle apparaten afmelden** in het
accountmenu van de website (bevestig met **Overal afmelden**; dat meldt elk apparaat van het account af). In
Tournament Live doet **Afmelden** hetzelfde als `sign-out`; **Offline werken** vergeet de koppeling alleen op deze pc
en meldt dat ook.

### Tournament Live naar de website

1. Kies in Tournament Live **Verbinden met Tournament Manager** (later **Toernooi wijzigen**), rond de aanmelding
   in de browser af en kies de avond in **Toernooi kiezen**. Die keuze is alleen een voorstel; je kunt hem voor of
   na de run maken.
2. Start de feeds (**Videobestand toevoegen** of een capturekaart, daarna **Alles starten**). Tournament Live kan
   een bekende capturekaart zelf toevoegen, als extra bron op Groep 1. Staat er ook een video op Groep 1, dan
   stopt **Alles starten** met *Koppel iedere feed aan precies één verschillende groep*: selecteer de extra bron
   en kies **Selectie verwijderen**, of geef hem een eigen groep, en start opnieuw.
3. Open op de website de avond, ga naar Stap 5 (Stap 9 voor de finalegroepen) en zoek de run onder **Beschikbare
   Tournament Live-opnamen**. Kies de groep bij **Koppelen aan groep** en daarna **Gecontroleerde opname
   koppelen**. De races wachten als bewijs in afwachting tot je ze accepteert.

### Capturedelegaties en een feed terugtrekken

Een rostermatch opent de openbare live-weergave nooit zelf. Een Tournament Live-feed wordt alleen openbaar als jij
(of een beheerder) hem bevestigt, of als hij komt van een account waaraan jij de live-capture voor deze avond hebt
gedelegeerd. Tot dan toont de website bij de run *Wacht op de toernooileider*, en meldt Tournament Live dat het op de
toernooileider wacht.

- **Delegeren:** kies in Stap 5 (Stap 9 voor de finalegroepen) onder **Live-capturedelegaties** het account van de
  capture-operator en **Geldig voor** (standaard 12 uur, maximaal 7 dagen), en daarna **Live-capture delegeren**. Een
  wachtende run biedt ook **Live-capture delegeren aan … (12 uur)**. Een account verschijnt daar zodra zijn
  Tournament Live met de avond is verbonden en op **START** heeft gedrukt. De volgende race waarvan de namen bij de
  groepslijst passen, opent dan de openbare weergave.
- **Intrekken:** kies **Intrekken** naast de delegatie. De feeds van dat account verdwijnen direct van de openbare
  weergave; de races blijven voor jouw controle.
- **Feed terugtrekken:** kies bij een openbare run **Deze live-feed terugtrekken** en klik nogmaals om te bevestigen.
  De races blijven; alleen jij kunt hem weer openen met **Live-koppeling handmatig bevestigen**, een rostermatch niet.
- **In de app:** de MK8DX Android-app toont in Stap 5/9 van de avond hetzelfde paneel **Live-capturedelegaties**,
  dezelfde snelkoppeling bij een wachtende run en hetzelfde terugtrekken (twee keer tikken).

### Later koppelen

Een avond die zonder verbinding is verwerkt, staat volledig op je pc: `Output_Results\` bevat de Excel-werkmap, de
CSV en `*_TournamentRaceResultsV1.json`. Tournament Live zonder verbinding schrijft ook zijn Excel-werkmap: als je
de feeds stopt, als de analyse klaar is, of als je het venster sluit terwijl er nog feeds lopen (hij stopt ze eerst).
De bestanden blijven na het sluiten in `Live_Output\exports` (**Exports openen**). Wordt Live hard afgebroken
voordat de feeds stoppen, dan ontbreekt die laatste werkmap; de opnamen blijven bewaard en Tournament Analysis of
de Processor maakt er dezelfde werkmap van. Achteraf wordt er niets vanzelf verstuurd; breng hem op een van deze
manieren naar de website:

- In de groep op de website: **Offline terugval: opgeslagen Live-/Processor-uitslagbestand importeren** met de
  JSON, of de Excel-import van de groep. Elke herkende naam moet eerst aan een speler gekoppeld zijn; een import
  weigert een groep zolang er een naam niet gekoppeld is.
- Een beheerder: **Beheer → Toernooien → Canonieke race-uitslagen importeren**. Geïmporteerde races blijven privé
  tot ze gepubliceerd zijn.
- Met TournamentConnect: `.\TournamentConnect.cmd sign-in`, daarna
  `.\TournamentConnect.cmd send <name>_TournamentRaceResultsV1.json`. Het vraagt de avond, de groep en het eerste
  racenummer; de races komen in **Binnenkomende uitslagen**. Is de website niet bereikbaar, dan blijft het bestand
  staan; verstuur het later opnieuw.
- In Tournament Live: kies je na een afgeronde sessie de avond met **Verbinden met Tournament Manager**, dan biedt
  Live die afgeronde sessie aan die avond aan. Uploads die mislukten terwijl Live verbonden was, worden bewaard en
  opnieuw verstuurd, vanzelf of met **Upload opnieuw proberen**, alleen voor hetzelfde aangemelde account. Een
  sessie met **Offline werken** wordt niet bewaard voor upload; gebruik voor dat bestand een van de routes
  hierboven.

Aanmelden voegt twee dingen toe: de lijst van avonden waarvoor je mag afleveren, en tijdens de avond de live-feed
(`target`), die elke race naar de gekozen groep stuurt zodra Tournament Live hem herkent. In beide gevallen telt
een race pas als je hem in **Binnenkomende uitslagen** hebt bevestigd.

### Controleren wat er gelezen is

OCR kan een naam, een plaats of een opgetelde score verkeerd lezen. Vergelijk elke race met het scherm of de
opname voordat je hem bevestigt. Een race die Tournament Live heeft gemarkeerd (bijvoorbeeld een totaal dat niet
klopt) zegt dat op zijn kaart in **Binnenkomende uitslagen**. Daar kun je elke waargenomen naam en elk totaal vóór
de race corrigeren; de website berekent dan het totaal na de race en de positie opnieuw uit de racepunten, en de
API controleert die som nogmaals bij het bevestigen (zie [Tournament Live op een lokale laptop](../../../product/README_TOURNAMENT_LIVE_LAPTOP.md)).

Zonder gekozen taal bepalen de tools de taal van elke console zelf, aan de raceteller aan het begin van elke
race ("1st Race", "Race 1", "Rennen 1", ...): zodra twee tellers dezelfde taal tonen, worden baannamen alleen nog in
die taal gelezen. In Tournament Live kun je de taal per console nog steeds kiezen; een gekozen taal wordt gebruikt
zoals gekozen. Een baan die niet herkend wordt, blijft `UNKNOWN` in de werkmap en de andere races worden gewoon
geëxporteerd; het resultaatbestand laat die race weg, dus vul de baan in de werkmap in voordat je hem importeert.

De tools lezen het spel in de 15 consoletalen. Tournament Live doorstond een fysieke acceptatierun op 1× met het
v0.2.2-pakket: drie bron-pc's speelden opgenomen kwalificatievideo's af in hun eigen capturekaarten
([issue #137](https://github.com/fromthelake/MK8DX-Ecosystem/issues/137)). Een videoreplay zonder capturekaart
test het capturepad niet.

## Een toernooi verwijderen vraagt om een e-maillink

Een concept verwijderen of een toernooi weghalen, op de website of in de Android-app, vraagt eerst om een nieuwe
bevestiging. Het venster **Bevestig met een nieuwe e-maillink** legt uit waarom; **Stuur de link** stuurt een
eenmalige link naar het eigen adres van je account. De link werkt één keer, 10 minuten lang. Open hem op een
willekeurig apparaat en druk op **Deze actie bevestigen**; het verwijderen gaat daarna vanzelf verder. De bevestiging
geldt 10 minuten, alleen voor die browser of app. Het runnen van de avond (deelnemers, groepen, scores, afronden)
vraagt er nooit om, en een offline installatie thuis of op de club zonder e-mail vraagt er helemaal niet om. Geen
e-mail? Kijk in je spammap en stuur een nieuwe link; werkt de e-mail van de community niet, dan kan wie de server
beheert de link daar uitgeven (zie
[Beheer](../../../OPERATIONS_NL.md#als-e-mail-niet-werkt-een-gevaarlijke-actie-bevestigen-vanaf-de-server)).

## Zelf de tools bouwen

`python tooling/tournament/build_windows_package.py --output <new folder> --version local` vanuit een kloon bouwt
hetzelfde pakket; zie [Clients bouwen](../../../CLIENT_BUILDS.md).
