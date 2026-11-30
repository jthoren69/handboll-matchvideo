# handboll-matchvideo

## Syfte

Göra matchvideo från Solidsport användbar för videoanalys i handboll. Från en videofil och ett
Profixio-matchnummer skapas klippt matchfil (utan omkodning), kapitel, undertexter (.srt),
arbetsprotokoll (CSV) och taggfil (XML) för analysverktyg.

Körs lokalt på en ThinkPad (Linux) med Python och ffmpeg. Inga molntjänster.

## Struktur

| Sökväg | Innehåll |
|---|---|
| `matchvideo/` | Python-paketet, körs med `python3 -m matchvideo` (bara standardbiblioteket och ffmpeg) |
| `matchvideo/profixio.py` | Händelser ur den publika matchsidan |
| `matchvideo/tavla.py`, `mallar.py` | Avläsning av resultattavlan med sifferglyfer |
| `matchvideo/ljud.py` | Publikjubel i ljudspåret |
| `matchvideo/synk.py` | Händelse till videotid |
| `matchvideo/klipp.py`, `utdata.py` | Klippning, kapitel, srt, CSV, XML |
| `matchvideo/cli.py` | Kommandoraden för en match |
| `matchvideo/matcher.py` | Matchnummer ur klubbens lagsidor (datum och motståndare) |
| `matchvideo/batch.py` | Alla matcher, `python3 -m matchvideo.batch` |
| `tools/` | Hjälpskript, bl.a. kontrollen av repots innehåll |
| `tests/` | Enhetstester med påhittade data |
| `.github/workflows/` | CI: repokontroll och tester |

Lokalt, utanför repot:

| Sökväg | Innehåll |
|---|---|
| `/mnt/datadisk2/solidsport/` | Videofiler som `hamta.sh` laddar ner. Endast läsning. |
| `/mnt/datadisk2/solidsport/output/` | All utdata och mellanlagring per match |
| `data/` (i repot, ignoreras av git) | Matchmappning, körläge och sammanställning |

## Regler

- **Aldrig i git:** videofiler, bilder ur video, matchdata, spelarnamn eller signerade länkar.
  Det gäller även tester, exempel, commitmeddelanden och issues. Testdata ska vara påhittade.
- Utdata skrivs till `/mnt/datadisk2/solidsport/output/`.
- Rör inte filerna i `/mnt/datadisk2/solidsport/` som `hamta.sh` laddar ner (videofiler, `.part`,
  `lista.tsv`, `hamta.log`, skriptet självt). Läs videofiler, ändra eller flytta dem aldrig.
- Spelarnamn skrivs bara till lokal utdata, och bara när det begärs uttryckligen.
- Signerade länkar sparas inte på disk och skrivs inte ut i loggar eller felmeddelanden.
- Videon klipps utan omkodning.
- Sifferglyferna i `mallar.py` är typsnittsmallar utan annat bildinnehåll och får finnas i koden.
- Händelser läses ur den publika matchsidans inbäddade data. Den signerade länk som sidan
  innehåller anropas inte.
- Commitmeddelanden: `<område>: <vad>`, och `Fixes #<nr>` när ett issue blir klart.
- Kör före commit: `python3 tools/kontrollera_repo.py` och
  `python3 -m unittest discover -s tests -t .`.

## Att veta om underlaget

- Resultattavlan är inbränd överst till vänster eller (nyare variant) centrerad: lag, ställning,
  klocka, halvlek. Äldre sändningar har annat typsnitt i klockan, och några visar bara ställningen.
- Videon kan börja mitt i en halvlek, och vissa sändningar har inbränd grafik med spelarnamn.
- Klockan börjar oftast om från 00:00 i andra halvlek, men löper i vissa videor 0–60 min, ibland med
  halvlekssiffran kvar på 1 (även när den börjar om). Den kan sättas igång sent, och ställningen
  uppdateras inte alltid.
- Profixios händelser "Start första halvlek" och "2:a halvlek startades" registreras flera minuter
  för tidigt. Använd dem inte som synkpunkt.
- Klockslag minus matchtid är konstant mellan speluppehåll (±1 s) och hoppar vid time-out och skada.
- Tavlans klocka kan backa efter ett uppehåll; händelser ligger vid första tillfället, för mål
  avgör ställningsbytet. Klockan kan också hoppa framåt.
- Protokollets måltid är 0,5–5,5 s efter målet i bild. Publikjublet ger tiden på ungefär ±1,5 s.
- Tavlans ställning uppdateras normalt cirka 6 s efter protokollets klocktid.
