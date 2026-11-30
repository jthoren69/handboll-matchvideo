# Händelseappen – så används den

Adress: <https://jthoren69.github.io/handboll-matchvideo/>. Ingen inloggning och ingen server; allt sparas i
webbläsaren på den enhet som används. Exportera efter matchen.

## Installera på telefonen

Öppna adressen med nät. iPhone: Dela → Lägg till på hemskärmen. Android: menyn → Installera appen.
Starta en gång från ikonen och vänta tills ”Offline OK” visas.

## Liveläge

1. Ny session → Live. Fyll i datum, motståndare, eventuellt Profixio-nummer och om VI är hemma eller borta.
2. Tryck på lagets fasknapp när anfallet börjar. Tryck ett utfall när det slutar; motståndarens anfall börjar då.
3. Zonrutan visas två sekunder. Hinner du inte sparas avslutet utan zon.
4. `Stopp` vid halvtid, skada och time-out. Nästa fasknapp börjar ett nytt anfall.
5. `Ångra senaste` tar bort senaste taggen. Rulla nedåt för att ändra tidigare taggar och skriva text.
6. Efter matchen: `Exportera JSON` (rulla nedåt). Filen läses in i efterhandsläget eller i verktyget.

**Vissla (valfritt):** tryck ”🔇 Vissla av” i sidhuvudet och tillåt mikrofonen. När appen hör en vissling
visas ”vissla 3 s sedan” på `Avblåsning` och `Stopp`. Trycker du inom 8 s får taggen visslans tid. Appen byter
aldrig fas själv. Känsligheten ställs längst ned. Inget ljud sparas.

Kontrollera före matchen att ”Skärm tänd” visas. Stäng av automatiskt lås om telefonen inte klarar det.

## Efterhandsläge

1. Ny session → Efterhand. `Öppna video` (klippt fil eller originalfil). Videon laddas aldrig upp.
2. `Läs in protokoll (CSV)` ger protokollets händelser på tidslinjen. Namn läses aldrig in.
3. `N` går till nästa flaggade händelse. Spola till rätt bild och tryck `I` för att flytta den, eller
   `Enter` om den stämmer. `Delete` tar bort den.
4. Tagga med knapparna eller kortkommandona (`?` visar alla).
5. `Läs in taggar (JSON)` tar in livetaggar. De synkas mot protokollets mål; stämmer det inte, välj en
   livetagg, spola till rätt bild och tryck `Synka här`.
6. `Exportera JSON`. Verktyget (`docs/verktyget.md`) gör sedan VLC-paketet och nyckeltalsrapporten.

Efter att sidan laddats om måste videofilen öppnas igen. Taggarna ligger kvar.

## Att prova på riktig telefon (inte verifierat)

- Haptisk bekräftelse på iPhone: Safari saknar vibrationsstöd. Appen använder ett omkopplarknep som
  fungerat i iOS 18.
- Wake Lock i installerad app på iPhone (kräver iOS 18.4 eller senare).
- Batteritid under en hel match (krav N4), med och utan mikrofonen på.
- Visseldetekteringen med telefonens mikrofon i hallen: trösklarna kommer från kamerans ljud (`docs/vissla.md`).
