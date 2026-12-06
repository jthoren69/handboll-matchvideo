# Utredningar med Gemini (etiketten `utredning`)

Status: byggd 2026-11-30 (#4). Körs via Vertex AI med `GCP_SA_KEY`; `GEMINI_API_KEY` (AI Studio) är reserv.

## Vad det är

När repots ägare sätter etiketten `utredning` på ett issue startar en GitHub Actions-körning. Den skickar issuet till Gemini och postar svaret som en kommentar med rubriken `📋 Gemini Utredningsrapport`. Sidfoten visar modell, nivå, tokens och en uppskattad kostnad.

## Så används det

Ordningen är viktig. Annars kan flera körningar starta, med halvfärdig text eller fel nivå.

1. Skapa issuet **utan etiketter** och skriv klart titel och beskrivning: frågan, bakgrunden och vad som ska levereras.
2. Sätt eventuellt en nivåetikett: `ai:standard` eller `ai:djup`. Utan nivåetikett körs `snabb`. Etiketterna `ai:*` startar ingenting själva.
3. Sätt `utredning` **sist**, som ett eget steg.
4. Rapporten kommer som kommentar efter mindre än en minut (snabb) upp till några minuter (djup).
5. **Ny körning:** sätt en nivåetikett (`ai:snabb`, `ai:standard` eller `ai:djup`) på ett issue som redan har `utredning`. Det kör alltid om, på den nivån. Att ta bort och sätta tillbaka `utredning` kör inte om när en rapport redan finns. Har issuet flera `ai:`-etiketter gäller den som just sattes.

Bara repots ägare kan starta en utredning. Sätter någon annan etiketten hoppar jobbet över (villkoret `github.actor == github.repository_owner`) och inget anrop görs.

## Vad Gemini ser

- Issuets **titel och beskrivning**.
- Filer **i det här repot** som nämns med sökväg i beskrivningen, till exempel `` `docs/UTREDNING.md` ``. Andra filer, kommentarer och lokala data skickas inte.

Därför gäller:
- **Inga personuppgifter** i ett utredningsissue: inga spelarnamn, personnummer eller bilder på personer.
- **Inga hemligheter eller länkar med åtkomst:** inga nycklar, lösenord eller nedladdningslänkar till video.
- **Rapporten är underlag, inte beslut.** Påståenden kontrolleras innan något byggs på dem, och det som håller förs in i `docs/` med status (verifierat, obekräftat, avvisat).

## Säkerhet

- Arbetsflödet: `.github/workflows/gemini-investigator.yml`. Trigger `issues: labeled`, för `utredning` eller en `ai:`-etikett när `utredning` redan finns, och bara när repots ägare satte etiketten. Rättigheter på jobbnivå: `issues: write`, `contents: read`; inga andra.
- Inget externt repo checkas ut och ingen PAT används. Hemligheter: `GCP_SA_KEY` (JSON-nyckel för ett tjänstekonto med rollen Vertex AI User; används i första hand och faktureras på Google Cloud-kontot) och `GEMINI_API_KEY` (API-nyckel från AI Studio, `AIza…` på en rad; används bara om `GCP_SA_KEY` saknas och kräver förbetalt saldo i AI Studio). `GITHUB_TOKEN` skriver kommentaren. Beslut Jan 2026-11-30, avvikelse från #4 som angav bara `GEMINI_API_KEY`.
- Actions är pinnade till commit-SHA: `actions/checkout` v4.3.1 (`34e1148`) och `actions/setup-python` v5.6.0 (`a26af69`).
- Ingen `pull_request_target` och inga utskrifter av miljövariabler. Saknas båda hemligheterna avbryts jobbet innan något anrop görs.
- `.github/workflows/repo-hygiene.yml` stoppar push och PR med videofiler, signerade nedladdningslänkar och nyckelliknande strängar (`.github/scripts/check_forbidden.sh`, går också att köra lokalt).

## Verktyget

Koden är en kopia av [Jan-Christian-Thoren/gemini-tools](https://github.com/Jan-Christian-Thoren/gemini-tools) i `.github/gemini-tools/`:

| Fil | Roll |
| --- | --- |
| `tools/investigate.py` | Läser issuet, väljer nivå, anropar Gemini och postar rapporten |
| `core/client.py`, `core/tiers.py` | Modellval, reservmodell, tidsgränser, kostnad och sidfot |
| `config/gemini-tiers.yml` | Nivåerna `snabb`, `standard`, `djup`: modeller, gränser och pristabell (uppskattning) |
| `requirements.txt` | Beroenden, utan testverktyg |

**Källa:** gemini-tools commit `a6390ef1d1e688f262816745d30f2e1b9f549267` (2026-11-30). Varje kopierad fil har samma uppgift överst.

**Uppdatera:** kopiera samma filer från en ny commit i gemini-tools, byt SHA i filhuvudena och här, och kontrollera att arbetsflödet fortfarande bara behöver `GCP_SA_KEY` eller `GEMINI_API_KEY`. Ändra inte kopian på plats.

Rollen (`.github/gemini_role.md`) är repots egen och styr svarsformen: fria frågor får rena svar, utredningar en kort struktur.
