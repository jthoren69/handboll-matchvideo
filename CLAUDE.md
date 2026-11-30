# handboll-matchvideo

## Syfte

Göra matchvideo från Solidsport användbar för videoanalys i handboll. Från en videofil och ett
Profixio-matchnummer skapas klippt matchfil (utan omkodning), kapitel, undertexter (.srt),
arbetsprotokoll (CSV) och taggfil (XML) för analysverktyg.

Körs lokalt på en ThinkPad (Linux) med Python och ffmpeg. Inga molntjänster.

## Struktur

| Sökväg | Innehåll |
|---|---|
| `matchvideo/` | Python-paketet, körs med `python3 -m matchvideo` |
| `tools/` | Hjälpskript, bl.a. kontrollen av repots innehåll |
| `tests/` | Enhetstester med påhittade data |
| `.github/workflows/` | CI: repokontroll och tester |

Lokalt, utanför repot:

| Sökväg | Innehåll |
|---|---|
| `/mnt/datadisk2/solidsport/` | Videofiler som `hamta.sh` laddar ner. Endast läsning. |
| `/mnt/datadisk2/solidsport/output/` | All utdata och mellanlagring |

## Regler

- **Aldrig i git:** videofiler, bilder ur video, matchdata, spelarnamn eller signerade länkar.
  Det gäller även tester, exempel, commitmeddelanden och issues. Testdata ska vara påhittade.
- Utdata skrivs till `/mnt/datadisk2/solidsport/output/`.
- Rör inte filerna i `/mnt/datadisk2/solidsport/` som `hamta.sh` laddar ner (videofiler, `.part`,
  `lista.tsv`, `hamta.log`, skriptet självt). Läs videofiler, ändra eller flytta dem aldrig.
- Spelarnamn skrivs bara till lokal utdata, och bara när det begärs uttryckligen.
- Signerade länkar sparas inte på disk och skrivs inte ut i loggar eller felmeddelanden.
- Videon klipps utan omkodning.
- Commitmeddelanden: `<område>: <vad>`, och `Fixes #<nr>` när ett issue blir klart.
- Kör `python3 tools/kontrollera_repo.py` före commit.

## Att veta om underlaget

- Resultattavlan är inbränd överst till vänster: lag, ställning, klocka (från 00:00 per halvlek), halvlek.
- Profixios händelser "Start första halvlek" och "2:a halvlek startades" registreras flera minuter
  för tidigt. Använd dem inte som synkpunkt.
- Klockslag minus matchtid är konstant mellan speluppehåll (±1 s) och hoppar vid time-out och skada.
