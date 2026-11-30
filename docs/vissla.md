# Visseldetektering (kravspec kapitel 6)

Status: **mätt offline mot testmatchens ljud 2026-11-30**. Inte provad i hallen med en telefon.

## Så fungerar den

`app/js/vissla.js`, samma kod i appen och i mätningen. Spektrum som webbläsarens `AnalyserNode`
(fftSize 2048, Blackman, ingen utjämning), en ruta var 21:a ms.

1. Starkaste toppen i 3,3–4,3 kHz. Toppen (±2 bin) ska ha minst **−5 dB** av energin i 300–8 000 Hz
   (tröskeln, justerbar) och ligga minst 6 dB över medel i bandet (smal ton, inte brus).
2. Rutor i följd, med högst 150 Hz frekvensändring mellan rutor och 50 ms avbrott, bildar en ton.
3. Tonen godtas om den varar minst **150 ms** och dess frekvens håller sig inom **250 Hz**. Kravet på stabil
   frekvens skiljer visslan från sång och rop, som glider.
4. Toner inom 600 ms slås ihop till en vissling. Ut kommer starttid, längd, frekvens och styrka.

Känsligheten i appen: låg −3 dB, normal −5 dB, hög −7 dB.

## Mätning

`node tools/vissla_matning.mjs VIDEO --protokoll P.csv --facit F.json` (bara tider sparas, inget ljud).
Underlaget är den klippta filen från 2026-11-28 (68 min, ljud från kamerans mikrofon).

**Facit:** två segment om 5 min (ett per halvlek) märktes för hand i spektrogram. En domarvissla syns som en
platt linje kring 3,4–4,0 kHz med överton kring 7,8 kHz. Kandidaterna kom från en lös detektor
(−10 dB, 100 ms, 3,0–4,6 kHz, utan stabilitetskrav), totalt 77 i segmenten: 21 visslor, 5 osäkra och 51 andra ljud.
Osäkra räknas varken som träff eller falsklarm.

| Tröskel | Träffsäkerhet | Precision | Falsklarm/min | Larm/min hela matchen | Avblåsningar* | Avkast efter mål* |
|---|---|---|---|---|---|---|
| −7 dB (hög) | 86 % (18/21) | 90 % | 0,2 | 2,15 | 7/14 | 41/44 |
| **−5 dB (normal)** | **86 % (18/21)** | **90 %** | **0,2** | **1,62** | **7/14** | **33/44** |
| −4 dB | 81 % (17/21) | 94 % | 0,1 | 1,32 | 5/14 | 28/44 |
| −3 dB (låg) | 71 % (15/21) | 100 % | 0 | 1,07 | 4/14 | 23/44 |

\* Andel protokollhändelser med en detektion i fönstret: tilldömd 7-m, utvisning, varning och time-out
(−8 till +4 s), avkast efter mål (+3 till +45 s). Grovt mått: protokollets videotid kan vara några sekunder fel,
och det långa fönstret efter mål kan fångas av ett falsklarm.

Vid normal tröskel blir det alltså omkring 14 falsklarm per match och 1–2 kandidater per minut i appen.

**Falsklarm som syns:** rop och sång med en kort platt ton, korta skosmällar kring 3,0–3,1 kHz med överton
kring 6 kHz och sekretariatets signal (många jämnt fördelade övertoner). Signalen ligger utanför bandet utom
när en överton faller i det.

**Missade visslor:** korta signaler (under 150 ms) och visslor som dränks av publiken.

## Begränsningar

- Facit är 10 minuter, märkt i spektrogram och inte genom att lyssna. Trösklarna är valda mot samma facit, så
  siffrorna är troligen något för goda.
- Visslor som den lösa detektorn missade finns inte i facit. Träffsäkerheten räknas mot de visslor som syns.
- Kameran stod på läktaren. En telefon vid sidlinjen hör domaren och skorna bättre, men också bänken.
  Kalibrera i hemmahallen (kravspec 6) innan trösklarna används för något annat än kandidater.
- Batteritiden med mikrofonen på är inte mätt (N4).

## I appen

Liveläget: *Vissla* slås på i sidhuvudet. Kandidaterna ändrar aldrig fas. Kommer en vissling och taggaren inom
8 s trycker **Avblåsning** eller **Stopp**, får taggen visslans tid i stället för tryckets (ett tryck, F8).
Kandidaterna sparas med tid och styrka i sessionen (`session.vissel`), inget ljud.
