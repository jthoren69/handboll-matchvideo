# Verktyget: slå ihop taggar och skapa VLC-paket

```
python3 -m matchvideo.paket STAM [TAGGFIL.json ...]
```

`STAM` är matchens filer i utkatalogen utan ändelse, t.ex. `…/output/2030-01-01_Match_abc` (det går också att
ange protokollfilen). Verktyget läser `STAM_protokoll.csv` och `STAM_klippt.mp4` och, om de finns,
`STAM_tavla.json` och `STAM_handelser.json`. Taggfilerna är appens JSON-export, hur många som helst.

| Val | Betydelse |
|---|---|
| `--vi hemma\|borta` | vilket lag som är VI; annars ur exportfilerna (krävs utan taggfil) |
| `--lag HEMMA,BORTA` | lagförkortningar, om de inte kan härledas ur protokollet |
| `--utkatalog` | standard `STAM_paket/` |
| `--utan-video` | skriv ingen ny mp4; spellistorna pekar då på den klippta filen |

## Utdata

| Fil | Innehåll |
|---|---|
| `…_paket.mp4` | den klippta filen utan omkodning, kapitel för halvlekar, mål, utvisningar, time-outs och markeringar |
| `…_paket.srt` | löpande: ställning, matchtid, fas, spelform; händelser och markeringstext |
| `spellistor/*.xspf` | per kategori och lag, med start- och stopptid; öppnas i VLC |
| `nyckeltal.html`, `.md` | per lag och halvlek, avslut per zon, över- och undertal, datakvalitet |
| `youtube.txt` | beskrivning med kapitel (minst 10 s), bara tröjnummer, ingen fri text |
| `…_paket.xml` | Sportscode XML för analysverktyg |
| `sammanslagen.json` | de sammanlästa taggarna; kan läsas in i appen igen |

Källfilerna ändras inte. Kör verktyget igen efter nya rättelser; utdatan skrivs över.

## Sammanläsning (kravspec kapitel 7)

1. **Efterhand före live.** Samma tagg-id: efterhandsversionen gäller, även borttagning. En tagg som gjorts
   fristående i efterhand ersätter en livetagg i samma grupp (fas, utfall) inom 8 s.
2. **Synk av livefiler.** Appens mål paras med protokollets mål för samma lag. Förskjutningen mellan appens
   klocka och videon är medianen, per halvlek. Originalinspelningen är obruten, så det räcker med en konstant.
   Har protokollet klockslag redovisas också skillnaden mot appens klocka. Minst tre mål och minst hälften av
   appens mål måste stämma inom 5 s, annars avbryts körningen.
3. **Protokollrättelser** från efterhandsläget gäller: flyttade händelser får ny videotid, borttagna utgår,
   godkända räknas inte längre som flaggade.
4. **Protokollet styr mål och 7-m.** Appens zon kopplas till protokollets mål för samma lag inom 10 s. Mål utan
   taggat anfall läggs till. Appmål som saknas i protokollet räknas inte som mål och flaggas.
5. **Anfall** härleds enligt `exportformat.md`. Ett anfall som bryts av `Stopp` och återupptas av samma lag i
   samma halvlek räknas som ett, utan pausen. Ett som bryts utan att återupptas räknas inte.
6. **Spelform** räknas ur protokollets utvisningar (2 min matchtid; matchklockan ur resultattavlan).
7. **Namn** läses aldrig in.

## Att tänka på

- Protokollet saknar i dag klockslag (#5). Synken går då direkt mot videotiderna i protokollet, och blir
  inte bättre än dem. Rätta flaggade händelser i efterhandsläget först.
- Anfallsmått, skotteffektivitet och räddningsprocent bygger på det som taggats. Rapporten visar hur stor
  andel av anfallen som har utfall.
- XML-filen är inte provad i ett analysprogram.
