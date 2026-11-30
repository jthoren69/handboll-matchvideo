# Exportformat för händelseappen (schemaversion 1)

Gemensamt för liveläge och efterhandsläge. JSON är rådata, CSV en platt tabell. Koder och zoner står i `app/kodschema.json`.

## JSON

| Fält | Innehåll |
|---|---|
| `format`, `schemaversion` | `handboll-taggar`, `1` |
| `kodschema`, `app` | schemats id och version, appens version |
| `exporterad` | ISO 8601 UTC |
| `tidsbas` | `video` (sekunder i videofilen) eller `klockslag` |
| `session` | `id`, `lage`, `match` (datum, motståndare, Profixio-nummer, `vi` hemma/borta), `video` (filnamn, längd, `typ` klippt/original), `klocka`, `segment`, `synk` |
| `taggar` | se nedan, även borttagna (`borttagen: true`) |
| `logg` | ändringar: `nr`, `tid`, `atgard` (skapa, andra, ta_bort, angra, importera, synk), `fore`, `efter` |

Tagg: `id`, `kod`, `grupp` (fas, utfall, ovrigt, emp), `lag` (vi, mot, null), `lag_manuell`, `start`, `slut`
(sekunder i video), `start_manuell`, `klockslag`, `mono_ms`, `segment`, `zon`, `text`, `kalla` (app, emp),
`ursprung`, `emp` (händelse-id, halvlek, matchtid, typ, tröjnummer, ställning, videotider), `kontroll`
(`flaggad`, `orsak`, `status` oklar/kontrollerad/rattad), `skapad`, `andrad`. Spelarnamn ingår aldrig.

Sammanslagning sker per tagg-id: senast ändrad vinner.

## CSV

Semikolon, UTF-8 med BOM, decimalkomma, bara aktiva taggar. Kolumner: `tagg_id`, `tidsbas`, `start_s`, `slut_s`,
`tid`, `klockslag`, `mono_ms`, `kod`, `namn`, `grupp`, `lag`, `zon`, `text`, `kalla`, `handelse_id`, `flaggad`, `status`.
