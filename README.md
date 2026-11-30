# handboll-matchvideo

Verktyg för att göra matchvideo från Solidsport användbar för videoanalys i handboll.

## Mål

- Klippa bort tid före match, halvtidspaus och tid efter match (utan omkodning).
- Koppla matchhändelser från det elektroniska matchprotokollet (Profixio/EMP) till tidpunkter i videon.
- Skapa kapitel, undertexter och taggfiler (XML) för analysverktyg som LongoMatch, Nacsport eller XPS.
- Ta fram ett arbetsprotokoll med videotid per händelse.

## Princip

- Videon laddas ner från Solidsport (iPad-inspelning, 720p, inbränd resultattavla med ställning, klocka och halvlek).
- Händelser hämtas från Profixio (mål, 7-m, utvisningar, time-outs med matchtid och klockslag).
- Synk mellan video och protokoll sker via resultattavlan i bild (OCR) eller manuella referenspunkter.

## Data och integritet

Repot innehåller bara kod och dokumentation. Videofiler, matchdata, spelarnamn och nedladdningslänkar
lagras lokalt och checkas aldrig in (se `.gitignore`).

## Status

Under uppbyggnad. Privat tills första versionen är klar.
