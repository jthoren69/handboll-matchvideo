# handboll-matchvideo

Verktyg för att göra matchvideo från Solidsport användbar för videoanalys i handboll.

## Kör

Kräver Python 3.10 och ffmpeg. Inga andra paket.

```
python3 -m matchvideo VIDEOFIL MATCHNUMMER --lag HEMMA,BORTA
```

`MATCHNUMMER` är Profixios matchnummer, `--lag` är förkortningarna på resultattavlan.
En match på 80 minuter tar två till tre minuter. Videofilen läses bara.

Utdata hamnar i `/mnt/datadisk2/solidsport/output/` (ändras med `--utkatalog`):

| Fil | Innehåll |
|---|---|
| `…_klippt.mp4` | Halvlek 1 och 2 med 30 s marginal, utan omkodning, med kapitel |
| `…_klippt.srt` | Händelse och ställning några sekunder vid varje händelse |
| `…_klippt.xml` | Taggar i Sportscode-format, 15 s före till 5 s efter |
| `…_protokoll.csv` | Arbetsprotokoll med videotid i original och klippt fil (semikolon, UTF-8) |
| `…_handelser.json`, `…_tavla.json` | Mellanlagrade händelser och avläsningar |

Kapitel, undertexter och taggar omfattar halvlekar (bara kapitel), mål, 7-m, utvisningar,
röda kort och time-outs. Arbetsprotokollet innehåller alla händelser.

Utan matchnummer, eller när protokollet saknar händelser, klipps bara halvlekarna (kapitel
”Halvlek 1” och ”Halvlek 2”).

### Alla matcher

```
python3 -m matchvideo.batch
```

Kör alla färdignedladdade videor i `/mnt/datadisk2/solidsport/`. Matchnummer söks på Profixio utifrån
datum och motståndare i filnamnet. Lokalt i `data/` (checkas aldrig in):

| Fil | Innehåll |
|---|---|
| `matcher.csv` | Videofil och matchnummer. Rätta för hand och sätt status `manuell`. |
| `korningar.json` | Redan körda matcher. De hoppas över tills `--om` anges. |
| `sammanstallning.md` | Datum, motståndare, antal händelser, flaggade och status |

Varje körning lämnar en logg, `…_korning.log`, i utkatalogen. `--mappa-om` söker matchnummer på nytt.
Innevarande säsongs lag anges med `--serielag SERIE/LAG` om det ändras.

Status ”kontrollera synken” betyder att färre än 80 % av målen stämmer med tavlans ställning, eller
att tavlan inte visar någon ställning. Lita inte på de kapitlen utan stickprov.

Vanliga val för en enstaka match:

- `--namn` lägger till spelarnamn och protokollets kommentarer i den lokala CSV-filen.
- `--referens 1=3:34` anger videotid för första målet i halvlek 1 när tavlan saknas eller inte
  går att läsa. Tar inte hänsyn till speluppehåll.
- `--handelser FIL.json` läser sparade händelser i stället för att hämta dem.
- `--marginal`, `--forskjutning`, `--utan-ljud`, `--las-om`, `--utan-video`: se `--help`.

## Så synkas video och protokoll

1. Resultattavlan läses två gånger per sekund (halvlek, klocka, ställning).
2. Varje händelse placeras där tavlans klocka når protokollets matchtid, minus 3 s.
3. Mål flyttas till starten på publikjublet nära den tiden.
4. Ställningsbytena på tavlan kontrollerar målen. Avvikelser över 5 s från det normala
   flaggas i arbetsprotokollet med `AVVIKELSE`.

Kolumnen `justerad` är `ja` när tiden kommer från publikljudet, ställningsbytet eller en manuell
referens i stället för från klockan.

## Begränsningar

- `klockslag` är tom. Den publika matchsidan innehåller inte händelsernas klockslag.
- Bara halvlek 1 och 2, inte förlängning eller straffkast.
- Två utföranden av tavlan kan läsas: listen upptill till vänster (även den äldre med annat
  typsnitt i klockan) och en centrerad list.
- En tavla som bara visar ställningen, utan klocka, kan inte synkas. Matchen får då status ”fel”.
- Vissa sändningar har inbränd grafik med spelarnamn. Verktyget tar inte bort den; titta igenom
  filmen före publicering.
- Har kameraoperatören skött klockan dåligt blir halvlekar och händelser fel. Se status.
- XML-filen är inte provad i något analysprogram.
- Är ett protokoll fört i efterhand kan kapitlet hamna några sekunder fel även efter justering.
  Kontrollera flaggade händelser.

## Utveckling

```
python3 tools/kontrollera_repo.py
python3 -m unittest discover -s tests -t .
```

## Data och integritet

Repot innehåller bara kod och dokumentation. Videofiler, matchdata, spelarnamn och nedladdningslänkar
lagras lokalt och checkas aldrig in. `.gitignore` och en kontroll i CI vaktar detta.

## Status

Första versionen. Privat tills vidare.

## Händelseappen

Statisk PWA i `app/`, publicerad med GitHub Pages. Lokalt:
`python3 tools/bygg_app.py /tmp/app && python3 -m http.server -d /tmp/app`.
Efterhandsläget öppnar en lokal mp4 och protokollets CSV; kortkommandon visas med `?`.
Se `docs/kravspec-handelseapp.md` och `docs/exportformat.md`.
