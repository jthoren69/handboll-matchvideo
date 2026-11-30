# Kravspecifikation – händelseapp för handboll

Status: **v1.0 godkänd** (2026-11-30). Underlag: utredning #3, verifierade data från #1 (testmatch 2026-11-28, Profixio 32696855). Gäller #2.

## 1. Syfte

En enkel app med två lägen och samma kodschema:

- **Liveläge** (mobil vid sidlinjen): en ideell taggare registrerar under match det som inte finns i matchprotokollet.
- **Efterhandsläge** (dator eller surfplatta): tränare eller analytiker taggar, kompletterar och rättar medan man tittar på filmen.

Taggarna läses ihop med Profixio (EMP) och videon och ger:

- **Lokalt:** VLC-paket (klippt mp4 med kapitel, undertext och spellistor per kategori) och en nyckeltalsrapport.
- **Publicerat:** olistad YouTube-film för internt bruk i laget och föreningen, med kapitel i beskrivningen.
- **Analysverktyg:** Sportscode XML (LongoMatch, Nacsport, Once, XPS).

## 2. Princip: registrera bara det som saknas

| Källa | Innehåll |
|---|---|
| **Profixio/EMP** (huvudkälla) | Mål med skytt, 7-m tilldömd/mål/miss, utvisningar, varningar, time-outs, halvlekar, klockslag per händelse |
| **Resultattavla i bild** | Videotid ↔ matchklocka, ställning, halvlek |
| **Appen** (det som saknas) | Anfallsfaser, avslut som inte blev mål, tekniska fel, zon, markeringar för tränaren, visselkandidater |

Appen dubbelregistrerar inte EMP-händelser, med ett undantag: **Mål** trycks även i appen, för att avsluta anfallet och ge zon. Appens mål används också som synkpunkter.

## 3. Roller

| Roll | Behov |
|---|---|
| Taggare (ideell, 1 person, mobil vid sidlinjen) | Max 1–2 tryck per händelse, enhandsgrepp, inga krav på förkunskaper |
| Tränare | Hoppa till anfall/kategori, nyckeltal, egna markeringar, tagga och rätta i efterhand |
| Administratör | Köra verktyget, publicera på YouTube |
| Spelare | Se filmen på mobil/TV via länk |

## 4. Kodschema v1

### 4.1 Fas (tillstånd, 1 tryck)
- `Anfall VI` · `Anfall MOT` · `Stopp` (halvtid, skada, time-out)

### 4.2 Utfall (avslutar pågående anfall, 1 tryck)
| Knapp | Byter fas automatiskt till |
|---|---|
| Mål | Motståndarens anfall |
| Räddning | Motståndarens anfall (ångra om returen tas) |
| Utanför / stolpe / täckt | Motståndarens anfall |
| Tekniskt fel | Motståndarens anfall |
| Tilldömd 7-m | Ingen ändring (utfallet hämtas från EMP) |

### 4.3 Zon (valfri, visas 2 s efter avslut)
`V6` · `M6/genombrott` · `H6` · `9 m` · `Kontring`. Hinner man inte trycka sparas avslutet utan zon. 7-m kommer från EMP.

### 4.4 Övrigt
- **Markera** – fri bokmärkesknapp ("titta här"). Valfri kort text i efterhand.
- **Avblåsning** – manuellt, eller bekräftad visselkandidat (se 6).

### 4.5 Inte i v1
Spelar-ID live, passningar, målzon (3×3), försvarsformation, assist. Schemat ska kunna utökas via JSON-konfiguration utan kodändring.

## 5. Funktionella krav

Prioritet: **M** = måste (v1), **B** = bör, **K** = kan (senare).

| Id | Krav | Prio |
|---|---|---|
| F1 | Välja match före start: datum, motståndare, Profixio-nummer (valfritt), vilket lag som är VI | M |
| F2 | Stora knappar enligt kodschemat, tydlig visning av aktuell fas och anfallstid | M |
| F3 | Varje tagg får klockslag (ms) och monoton tid. Appen sparar klockans avvikelse mot en referens vid start (t.ex. HTTP Date-huvud) om nät finns | M |
| F4 | Ångra senaste tagg och ändra utfall/zon på de 5 senaste | M |
| F5 | Fungerar helt utan nät under match. Data sparas löpande i telefonen (IndexedDB) | M |
| F6 | Export som JSON (rådata, schemaversion) och CSV via dela-meny/nedladdning | M |
| F7 | Skärmen hålls tänd (Wake Lock), haptisk bekräftelse per tryck | M |
| F8 | Visseldetektering kan slås på/av. Kandidater visas diskret ("vissla för 4 s sedan – koppla som avblåsning/stopp") och ändrar aldrig fas automatiskt | B |
| F9 | Halvtid/paus: "Stopp" stoppar anfallsklockan, nästa fasknapp startar ny | M |
| F10 | Fri text till markeringar efter match | B |
| F11 | Röstanteckning till markering | K |
| F12 | Flera taggare samtidigt (t.ex. en per lag) med sammanslagning | K |

### 5.1 Efterhandsläge (tagga medan man tittar på filmen)

| Id | Krav | Prio |
|---|---|---|
| E1 | Öppna en **lokal videofil** (originalfil eller klippt fil) i appen. Filen spelas i webbläsaren och laddas aldrig upp | M |
| E2 | Taggar får **videotid** direkt från spelaren, så ingen synk behövs. Exporten anger tidsbas `video` eller `klockslag` | M |
| E3 | Läsa in befintliga taggar från liveläge och verktyget (EMP-händelser, flaggade händelser) som en tidslinje. Klick på en tagg hoppar dit | M |
| E4 | Rätta, flytta (justera start/slut) och ta bort taggar. Lägga till nya taggar i efterhand. Ändringar loggas så att liveläget går att jämföra | M |
| E5 | Uppspelning: paus, 0,25–2× hastighet, bild för bild, ±5 s. **Kortkommandon** för alla knappar i kodschemat (dator) | M |
| E6 | Gå igenom flaggade händelser i tur och ordning ("nästa att kontrollera") | B |
| E7 | Markering med fri text direkt vid tagg, t.ex. "försvar för långt ut" | M |
| E8 | Spela upp en **YouTube-film** (olistad) med samma funktioner, via YouTubes inbäddningsspelare | B |
| E9 | Tagga spelare (tröjnummer) och målzon 3×3 i efterhand, när tid finns | K |
| E10 | Spara arbetet löpande i webbläsaren och exportera i samma format som liveläget. Verktyget slår ihop flera exportfiler | M |

## 6. Visseldetektering

- Bandpass ca 3,3–4,2 kHz, energikvot mot bredband, minst ca 150 ms stabil ton. Tröskel justerbar.
- **Kalibreras mot verkligt ljud** i hemmahallen. Första test mot ljudspåret i testmatchen (GT Söder 2026-11-28).
- Används som **hjälpmarkör** (avblåsning, stopp, klippgränser), inte för automatiska fasbyten. Utredningen bedömer falsklarm från skor, publik och sekretariatets signal som den stora risken.
- **Inget ljud sparas.** Bara tidpunkter och styrka.
- Krav för att gå vidare: träffsäkerhet och falsklarm redovisade, och manuell bekräftelse ska ta högst 1 tryck.

## 7. Sammanläsning (verktyget, #1 och #5)

0. **Taggar från efterhandsläget** har redan videotid. De översätts till originalfilens tid om de gjordes i den klippta filen, och har företräde framför livetaggar vid krock.
1. **Synk app ↔ EMP:** båda har klockslag. Offset räknas fram från appens mål mot EMP:s mål (median), och avvikelser flaggas.
2. **Synk EMP ↔ video:** resultattavla och publikjubel (finns i #1), plus klockslag (#5).
3. **Regler:**
   - EMP är huvudkälla för mål, 7-m, utvisningar och time-outs.
   - Appens zon kopplas till närmaste EMP-mål inom ±10 s.
   - Spelform (6 mot 5 / 5 mot 6) räknas ut från EMP:s utvisningar.
   - Anfall utan utfall flaggas.
4. **Personuppgifter:** namn från EMP tas bort vid inläsning. Bara lag, tröjnummer och händelse används.

## 8. Utdata

### 8.1 VLC-paket (lokalt, gratis)
- Klippt mp4 utan omkodning, med **kapitel för nyckelhändelser** (mål, utvisningar, time-outs, markeringar).
- **Undertext (.srt)**: ställning, matchtid, fas, spelform.
- **Spellistor (.xspf)** per kategori med start- och stopptid, t.ex. "Alla tekniska fel VI" och "Alla 9 m-avslut MOT". Spelas direkt i VLC utan nya videofiler.
- **Nyckeltalsrapport** (HTML eller Markdown): anfall, anfallseffektivitet, skotteffektivitet per zon, räddningsprocent, tekniska fel, anfallslängd, utfall i över- och undertal. Per lag och halvlek.

### 8.2 YouTube (internt bruk)
- Olistad film på en kanal som **föreningen** äger. Privat ger inga kommentarer.
- Beskrivning genereras:
  - första raden `00:00`
  - kapitel minst 10 s långa, närliggande händelser slås ihop
  - bara tröjnummer
- Valfritt: separata korta highlightfilmer per kategori (kräver omkodning).
- Uppladdning görs manuellt i v1. Automatisk uppladdning via YouTube API är K.

### 8.3 Analysverktyg
- Sportscode XML: tider i sekunder från videons start, start och slut för varje tagg, `ROWS` för alla koder. Rena knapptryck får fönster −6/+2 s.

## 9. Icke-funktionella krav

| Id | Krav |
|---|---|
| N1 | Webbapp (PWA) för iPhone/Safari och Android/Chrome. Installeras från hemskärmen. |
| N2 | Ingen inloggning och ingen server i v1. Data lämnar bara telefonen vid export. |
| N3 | Läsbar i starkt hallljus, knappar minst 15 mm, fungerar i liggande och stående läge. |
| N4 | Ett batteri räcker till en match med skärmen tänd och mikrofonen på. Mät på iPhone. |
| N5 | Öppen källkod i repot. Inga matchdata, namn eller ljud i git. |
| N6 | Svenskt gränssnitt. Kodschema och texter i konfigurationsfil. |

## 10. Integritet och rättigheter

- Lag- och zonnivå, inga prestationsdata per namngiven spelare.
- Föreningen beslutar om publicering på YouTube (samtycke eller policy). Olistad betyder att alla med länken kan se filmen och kommentarerna.
- Kontrollera Solidsports villkor för vidarepublicering av föreningens egna inspelningar.

## 11. Acceptanskriterier v1

1. En taggare registrerar en hel träningsmatch eller match på en telefon utan nät, och exporten läses in av verktyget.
2. Minst 90 % av anfallen har utfall (jämfört i efterhand med videon).
3. Synk: appens mål ligger inom ±5 s från EMP-målen efter offset.
4. VLC-paket, nyckeltalsrapport, YouTube-beskrivning och XML skapas för matchen.
5. Visseldetektering: träffsäkerhet och falsklarm redovisade mot testmatchens ljud.
6. Efterhandsläge: testmatchens klippta fil öppnas lokalt, de 14 flaggade händelserna gås igenom och rättas, och den nya exporten ger ett uppdaterat VLC-paket.

## 12. Öppna frågor

1. Vem taggar, och ska vi börja med bara VI eller båda lagen?
2. Vilken YouTube-kanal (föreningens) och vem äger den?
3. Hosting av appen: GitHub Pages när repot blir publikt.
4. Vilka händelsetyper EMP har aktiverade i serien. 7-m miss finns i testmatchen, skottmissar och tekniska fel finns inte.
5. Riktvärden för nyckeltal: utredningens siffror är obekräftade och används inte förrän de är verifierade.
