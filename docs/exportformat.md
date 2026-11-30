# Exportformat för händelseappen (schemaversion 1)

Gemensamt för liveläge och efterhandsläge. JSON är rådata, CSV en platt tabell. Koder och zoner står i `app/kodschema.json`.

## JSON

| Fält | Innehåll |
|---|---|
| `format`, `schemaversion` | `handboll-taggar`, `1` |
| `kodschema`, `app` | schemats id och version, appens version |
| `exporterad` | ISO 8601 UTC |
| `tidsbas` | `video` (sekunder i videofilen) eller `klockslag` |
| `session` | `id`, `lage`, `match` (datum, motståndare, Profixio-nummer, `vi` hemma/borta), `video` (filnamn, längd, `typ` klippt/original), `klocka`, `segment`, `synk`, `vissel` |
| `taggar` | se nedan, även borttagna (`borttagen: true`) |
| `logg` | ändringar: `nr`, `tid`, `atgard` (skapa, andra, ta_bort, angra, importera, synk), `fore`, `efter` |

Tagg: `id`, `kod`, `grupp` (fas, utfall, ovrigt, emp), `lag` (vi, mot, null), `lag_manuell`, `start`, `slut`
(sekunder i video), `start_manuell`, `klockslag`, `mono_ms`, `segment`, `zon`, `text`, `kalla` (app, emp),
`ursprung`, `vissel` (`styrka`, `varaktighet_ms`, `frekvens_hz` när taggen fått en visslas tid), `emp` (händelse-id, halvlek, matchtid, typ, tröjnummer, ställning, videotider), `kontroll`
(`flaggad`, `orsak`, `status` oklar/kontrollerad/rattad), `skapad`, `andrad`. Spelarnamn ingår aldrig.

Sammanslagning sker per tagg-id: senast ändrad vinner. Verktyget (`docs/verktyget.md`) låter dessutom
efterhandsläget gå före liveläget och skriver `sammanslagen.json` i samma format.

## Tid i liveläget

- `klockslag` är telefonens klocka vid trycket (millisekunder, UTC). Den korrigeras inte i filen.
- `session.klocka.avvikelse_ms` är referenstid − telefonens tid, mätt mot appserverns HTTP `Date`-huvud,
  med `osakerhet_ms`. Rätt tid är `klockslag + avvikelse_ms`. `null` om det aldrig fanns nät.
- `mono_ms` är millisekunder på en monoton klocka som börjar om vid varje sidladdning. Skillnader gäller
  bara mellan taggar med samma `segment`; `session.segment[].start` är segmentets nollpunkt.

## Visslor

`session.vissel`: `pa`, `kanslighet` (lag, normal, hog) och `kandidater`, alla visslor appen hört:
`klockslag` (start), `varaktighet_ms`, `frekvens_hz`, `styrka_db`, `segment`. Inget ljud. Se `docs/vissla.md`.

## Anfall

Anfallen lagras inte utan härleds ur fas- och utfallstaggarna (`app/js/modell.js`, provas mot
`tests/fall/anfall.json`):

- En fasknapp börjar ett anfall, `Stopp` avslutar det. Fasbyte utan utfall ger ett anfall utan utfall.
- Ett utfall avslutar anfallet och börjar motståndarens. Tilldömd 7-m byter inte anfall.
- Ett automatiskt påbörjat anfall som avbryts inom 5 s (retur, stopp) räknas inte.
- Utfallets lag följer fasen, utom när det satts för hand (`lag_manuell`).

## CSV

Semikolon, UTF-8 med BOM, decimalkomma, bara aktiva taggar. Kolumner: `tagg_id`, `tidsbas`, `start_s`, `slut_s`,
`tid`, `klockslag`, `mono_ms`, `kod`, `namn`, `grupp`, `lag`, `zon`, `text`, `kalla`, `handelse_id`, `flaggad`, `status`.
