"""Kopplar protokollets händelser till tidpunkter i videon.

Grunden är tavlans klocka. Ställningsbytena på tavlan används som kontroll, och för
mål förfinas tidpunkten med publikjublet i ljudspåret.

Så beter sig tavlan:
- Efter ett speluppehåll kan klockan ha gått några sekunder för långt och
  backar då när spelet återupptas. Samma klockvärde visas alltså två gånger.
  Händelser ligger vid första gången; för mål avgör ställningsbytet.
- Klockan kan hoppa framåt. Värden i hoppet räknas fram från tiden före.
- I paus visas andra halvlek med gammal klocka tills den nollställs.
- Klockan börjar antingen om från noll i andra halvlek eller löper vidare från
  halvlekens längd. Med löpande klocka kan halvlekssiffran stå kvar på 1.
- Klockan kan sättas igång sent, direkt på rätt matchtid.
- Ställningen uppdateras oftast några sekunder efter målet.
"""

from bisect import bisect_left
from dataclasses import dataclass
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

from .ljud import jubelstart
from .profixio import Handelse, Match
from .tavla import Avlasning

# Protokollets tid registreras strax efter händelsen. Kalibrerat mot bild på
# testmatchen, där målen föll 0,5–5,5 s före protokollets klocktid.
STANDARD_FORSKJUTNING = -3.0
STANDARD_HALVLEK = 30 * 60  # sekunder, när protokoll saknas
KORTASTE_HALVLEK, LANGSTA_HALVLEK = 25 / 30, 50 / 30  # rimlig videotid i förhållande till längden
# Jublet börjar i regel strax efter att bollen gått in.
JUBEL_FORSKJUTNING = -0.7
SOK_FORE, SOK_EFTER = 8.0, 3.0  # sökfönster för jubel kring tavlans klocktid
GRANS_AVVIKELSE = 5.0  # sekunder
BEKRAFTELSE = 4  # så många avläsningar krävs för att tro på ett klockvärde


@dataclass
class Lopp:
    """Ett stycke där klockan aldrig backar: videotid för stigande klockvärden."""

    tider: List[float]
    klocka: List[int]

    def videotid(self, sekund: int) -> Optional[Tuple[float, str]]:
        """Första videotid då klockan nådde sekund, eller None om loppet inte täcker den."""
        if not self.klocka[0] <= sekund <= self.klocka[-1]:
            return None
        i = bisect_left(self.klocka, sekund)
        if self.klocka[i] == sekund:
            return self.tider[i], ""
        beraknad = min(self.tider[i - 1] + (sekund - self.klocka[i - 1]), self.tider[i])
        hoppade = self.klocka[i] - self.klocka[i - 1] > 3
        return beraknad, "klockan hoppade på tavlan" if hoppade else ""


@dataclass
class Halvlek:
    nummer: int
    start: float  # videotid när klockan börjar gå
    slut: float
    lopp: List[Lopp]  # i videoordning; nytt lopp varje gång klockan backar
    referens: Optional[Tuple[float, int]] = None  # manuell (videotid, klockvärde)

    def kandidater(self, sekund: int) -> List[Tuple[float, str]]:
        """Alla tillfällen då matchklockan nådde sekund, det tidigaste först."""
        if self.referens is not None:
            return [(self.referens[0] + (sekund - self.referens[1]), "manuell referens")]
        if sekund <= 0:
            return [(self.start, "")]
        traffar = [t for t in (lopp.videotid(sekund) for lopp in self.lopp) if t is not None]
        if traffar:
            return traffar
        forsta = self.lopp[0]
        if sekund < forsta.klocka[0]:  # klockan sattes igång sent: räkna bakåt
            saknas = forsta.klocka[0] - sekund
            anm = "klockvärdet saknas på tavlan" if saknas > 3 else ""
            return [(max(forsta.tider[0] - saknas, self.start), anm)]
        if sekund - max(lopp.klocka[-1] for lopp in self.lopp) <= 3:
            return [(self.slut, "")]
        return []


@dataclass
class Synkad:
    handelse: Handelse
    videotid: Optional[float]  # sekunder i originalfilen
    justerad: bool = False
    kommentar: str = ""
    flaggad: bool = False


def _stammer(a: Tuple[float, int], b: Tuple[float, int]) -> bool:
    """Kan två avläsningar komma från samma klocka (går eller står)?"""
    (t1, k1), (t2, k2) = sorted((a, b))
    return 0 <= k2 - k1 <= t2 - t1 + 1.5


def _bekraftade(prov: Sequence[Tuple[float, int]]) -> List[Tuple[float, int]]:
    """Rensar bort enstaka avläsningar som inte stöds av grannarna."""
    ut = []
    for i, p in enumerate(prov):
        grannar = prov[max(i - BEKRAFTELSE, 0) : i] + prov[i + 1 : i + 1 + BEKRAFTELSE]
        if sum(_stammer(p, g) for g in grannar) >= BEKRAFTELSE:
            ut.append(p)
    return ut


def _halvlek_ur_prov(
    prov: Sequence[Tuple[float, int]], nummer: int, langd: int
) -> Optional[Halvlek]:
    """prov: (videotid, klocka inom halvleken) i videoordning."""
    # Nollan före avspark och efter slutsignal säger inget om när något hände.
    gar = [(t, k) for t, k in _bekraftade(prov) if k > 0]
    if len(gar) < 30 or max(k for _, k in gar) < 60:
        return None
    # Går klockan igång sent, direkt på rätt matchtid, räknas starten bakåt.
    start = max(gar[0][0] - gar[0][1], 0.0)
    slut = next((t for t, k in gar if k >= langd), gar[-1][0])

    lopp: List[Lopp] = []
    for t, k in gar:
        if not lopp or k < lopp[-1].klocka[-1]:
            lopp.append(Lopp([t], [k]))
        elif k > lopp[-1].klocka[-1]:
            lopp[-1].tider.append(t)
            lopp[-1].klocka.append(k)
    return Halvlek(nummer, start, slut, lopp)


def bygg_halvlek(avlasningar: Sequence[Avlasning], nummer: int, langd: int) -> Optional[Halvlek]:
    """Halvlek när klockan börjar om från noll och halvlekssiffran stämmer."""
    prov = [
        (a.t, a.klocka)
        for a in avlasningar
        if a.halvlek == nummer and a.klocka is not None and a.klocka <= langd + 5 * 60
    ]
    # Halvleken börjar när klockan står nära noll. Det som visas före är pausens rester.
    # Enstaka nollor som blinkar förbi i pausen räknas inte.
    sakra = set(_bekraftade(prov))
    forsta = next((i for i, p in enumerate(prov) if p[1] < 60 and p in sakra), 0)
    # En nolla utan spel efter sig är nollställningen efter halvleken. Det händer när
    # videon börjar mitt i halvleken.
    if sum(k >= 60 for _, k in prov[forsta:]) < 30:
        forsta = 0
    return _halvlek_ur_prov(prov[forsta:], nummer, langd)


def _andra_utan_siffra(
    avlasningar: Sequence[Avlasning], forsta: Halvlek, langd: int
) -> Optional[Dict[int, Halvlek]]:
    """Båda halvlekarna när siffran står kvar på 1 och klockan börjar om efter halvtid."""
    prov = [
        (a.t, a.klocka)
        for a in avlasningar
        if a.t > forsta.slut and a.klocka is not None and a.klocka <= langd + 5 * 60
    ]
    sakra = set(_bekraftade(prov))
    start = next((i for i, p in enumerate(prov) if p[1] < 60 and p in sakra), None)
    if start is None or max(k for _, k in prov[start:]) < langd / 2:
        return None
    andra = _halvlek_ur_prov(prov[start:], 2, langd)
    fore = [a for a in avlasningar if a.t < prov[start][0]]
    forsta_utan_andra = bygg_halvlek(fore, 1, langd)
    if andra is None or forsta_utan_andra is None:
        return None
    return {1: forsta_utan_andra, 2: andra}


def _pausen(prov: Sequence[Tuple[float, int]], langd: int) -> Optional[Tuple[int, int]]:
    """Index för första och sista avläsningen i det längsta stoppet kring halvtid."""
    basta: Optional[Tuple[float, int, int]] = None
    i = 0
    while i < len(prov):
        j = i
        while j + 1 < len(prov) and prov[j + 1][1] == prov[i][1]:
            j += 1
        if langd - 90 <= prov[i][1] <= langd + 5 * 60:
            varaktighet = prov[j][0] - prov[i][0]
            if basta is None or varaktighet > basta[0]:
                basta = (varaktighet, i, j)
        i = j + 1
    return (basta[1], basta[2]) if basta and basta[0] >= 60 else None


def _siffran_byter(
    prov: Sequence[Tuple[float, int]], siffror: Dict[float, Optional[int]], langd: int
) -> Optional[Tuple[int, int]]:
    """Utan stopp i halvtid: dela där halvlekssiffran stadigt blir 2."""
    for i, (t, k) in enumerate(prov):
        if siffror.get(t) == 2 and k >= langd - 90:
            if all(siffror.get(u) == 2 for u, _ in prov[i : i + 60]):
                return max(i - 1, 0), i
    return None


def _lopande_klocka(
    avlasningar: Sequence[Avlasning], langd: int
) -> Optional[Dict[int, Halvlek]]:
    """Halvlekar när klockan löper vidare i andra halvlek, annars None."""
    lasta = [a for a in avlasningar if a.klocka is not None]
    prov = _bekraftade([(a.t, a.klocka) for a in lasta])
    forbi = next((i for i, (_, k) in enumerate(prov) if k >= langd - 30), None)
    if forbi is None or max(k for _, k in prov) < langd + 8 * 60:
        return None
    # Börjar klockan om från noll efter halvtid är den inte löpande.
    if sum(1 for _, k in prov[forbi:] if 0 < k < langd / 2) > 60:
        return None
    paus = _pausen(prov, langd)
    utan_stopp = paus is None
    if utan_stopp:
        paus = _siffran_byter(prov, {a.t: a.halvlek for a in lasta}, langd)
    if paus is None:
        return None
    forsta = _halvlek_ur_prov(prov[: paus[0] + 1], 1, langd)
    andra = _halvlek_ur_prov(
        [(t, max(k - langd, 0)) for t, k in prov[paus[1] :] if k <= 2 * langd + 5 * 60],
        2, langd,
    )
    if utan_stopp:  # starten och slutet är okända: behåll hellre för mycket
        if forsta is not None:
            forsta.slut = prov[paus[0]][0]
        if andra is not None:
            andra.start, andra.slut = prov[paus[1]][0], prov[-1][0]
    return {h.nummer: h for h in (forsta, andra) if h is not None}


def bygg_halvlekar(
    avlasningar: Sequence[Avlasning], langd: int
) -> Tuple[Dict[int, Halvlek], List[str]]:
    """Halvlekarna enligt tavlan och anmärkningar om hur pålitlig den verkar."""
    anmarkningar: List[str] = []
    halvlekar = _lopande_klocka(avlasningar, langd)
    if halvlekar is not None:
        anmarkningar.append("löpande klocka")
    else:
        halvlekar = {
            n: h for n in (1, 2)
            if (h := bygg_halvlek(avlasningar, n, langd)) is not None
        }
        if 1 in halvlekar and 2 not in halvlekar:
            delade = _andra_utan_siffra(avlasningar, halvlekar[1], langd)
            if delade is not None:
                halvlekar = delade
                anmarkningar.append("halvlekssiffran står kvar på 1")
    if 1 in halvlekar and 2 in halvlekar and halvlekar[2].start < halvlekar[1].slut - 60:
        anmarkningar.append("halvlekarna överlappar, tavlan är opålitlig")
    for n, h in sorted(halvlekar.items()):
        videotid = h.slut - h.start
        if not KORTASTE_HALVLEK * langd <= videotid <= LANGSTA_HALVLEK * langd:
            anmarkningar.append(
                f"halvlek {n} är {videotid / 60:.0f} min i videon, kontrollera klippet"
            )
    return halvlekar, anmarkningar


def manuell_halvlek(match: Match, nummer: int, videotid: float) -> Halvlek:
    """Reserv: videotid för halvlekens första mål. Tar inte hänsyn till speluppehåll."""
    mal = [h for h in match.handelser if h.halvlek == nummer and h.typ == "mal"]
    if not mal:
        raise ValueError(f"Halvlek {nummer} har inget mål att utgå från.")
    sekund = mal[0].sekund
    # videotid avser målet i bild; klockan räknas från protokollets tid.
    start = videotid - sekund - STANDARD_FORSKJUTNING
    return Halvlek(
        nummer,
        max(start, 0.0),
        start + match.halvlekslangd,
        [],
        referens=(videotid - STANDARD_FORSKJUTNING, sekund),
    )


def stallningsbyten(
    avlasningar: Sequence[Avlasning], halvlekar: Dict[int, Halvlek]
) -> Dict[Tuple[int, int, int], float]:
    """(halvlek, hemma, borta) -> videotid då ställningen först visades stadigt.

    Halvleken avgörs av videotiden, eftersom tavlans halvlekssiffra kan vara fel.
    """
    andra = halvlekar[2].start if 2 in halvlekar else float("inf")
    byten: Dict[Tuple[int, int, int], float] = {}
    forra, forsta, antal = None, 0.0, 0
    for a in avlasningar:
        if a.hemma is None or a.borta is None:
            continue
        nyckel = (2 if a.t >= andra else 1, a.hemma, a.borta)
        if nyckel != forra:
            forra, forsta, antal = nyckel, a.t, 0
        antal += 1
        if antal == BEKRAFTELSE:
            byten.setdefault(nyckel, forsta)
    return byten


def stallningen_uppdateras(match: Match, byten: Dict[Tuple[int, int, int], float]) -> bool:
    """Visar tavlan ställningen för minst en tredjedel av målen?"""
    mal = [h for h in match.handelser if h.typ == "mal"]
    sedda = sum((h.halvlek, h.hemma, h.borta) in byten for h in mal)
    return bool(mal) and sedda * 3 >= len(mal)


def bekraftade_mal(
    synkade: Sequence["Synkad"], byten: Dict[Tuple[int, int, int], float]
) -> Tuple[int, int]:
    """(mål vars videotid stämmer med tavlans ställningsbyte, alla mål)."""
    mal = [s for s in synkade if s.handelse.typ == "mal"]
    stammer = 0
    for s in mal:
        byte = byten.get((s.handelse.halvlek, s.handelse.hemma, s.handelse.borta))
        if byte is not None and s.videotid is not None:
            stammer += -3 <= byte - s.videotid <= 25
    return stammer, len(mal)


def _normalt_slap(
    match: Match, halvlekar: Dict[int, Halvlek], byten: Dict[Tuple[int, int, int], float]
) -> float:
    """Hur långt efter klocktiden tavlan brukar uppdatera ställningen (median)."""
    slap = []
    for h in match.handelser:
        halvlek = halvlekar.get(h.halvlek)
        byte = byten.get((h.halvlek, h.hemma, h.borta))
        if h.typ != "mal" or halvlek is None or halvlek.referens is not None or byte is None:
            continue
        kandidater = halvlek.kandidater(h.sekund)
        if kandidater:
            slap.append(byte - kandidater[0][0])
    return median(slap) if slap else 0.0


def synka(
    match: Match,
    halvlekar: Dict[int, Halvlek],
    byten: Dict[Tuple[int, int, int], float],
    forskjutning: float = STANDARD_FORSKJUTNING,
    ljudnivaer: Sequence[float] = (),
) -> List[Synkad]:
    if not stallningen_uppdateras(match, byten):
        byten = {}  # tavlan duger inte som kontroll; anmärks en gång för hela matchen
    normalt = _normalt_slap(match, halvlekar, byten)
    resultat: List[Synkad] = []
    for h in match.handelser:
        halvlek = halvlekar.get(h.halvlek)
        if halvlek is None:
            resultat.append(Synkad(h, None, kommentar="ingen synk för halvleken", flaggad=True))
            continue
        manuell = halvlek.referens is not None
        if h.typ == "period":
            # Protokollets registreringstid för periodhändelser används inte.
            t = halvlek.slut if h.sekund >= match.halvlekslangd else halvlek.start
            resultat.append(Synkad(h, t, justerad=manuell))
            continue
        kandidater = halvlek.kandidater(h.sekund)
        if not kandidater:
            resultat.append(
                Synkad(h, None, kommentar="klockvärdet syns inte på tavlan", flaggad=True)
            )
            continue

        byte = None
        if h.typ == "mal" and not manuell:
            byte = byten.get((h.halvlek, h.hemma, h.borta))
        if byte is None:
            klocktid, anm = kandidater[0]
        else:  # välj det tillfälle som bäst stämmer med ställningsbytet
            klocktid, anm = min(kandidater, key=lambda k: abs(byte - k[0] - normalt))

        s = Synkad(
            h, max(klocktid + forskjutning, 0.0),
            justerad=manuell, kommentar=anm, flaggad=bool(anm) and not manuell,
        )
        if byte is None and kandidater[-1][0] - kandidater[0][0] > GRANS_AVVIKELSE:
            s.flaggad = True
            s.kommentar = _lagg_till(
                s.kommentar, "klockan visade tiden två gånger, första tillfället valt"
            )
        if h.typ == "mal" and not manuell:
            if byte is not None:
                _kontrollera_mal(s, byte - klocktid, normalt)
            elif byten:
                s.flaggad = True
                s.kommentar = _lagg_till(s.kommentar, "ställningen syns inte på tavlan")
            if ljudnivaer:
                _forfina_med_jubel(s, ljudnivaer, klocktid, byte, normalt)
        resultat.append(s)
    return resultat


def _kontrollera_mal(s: Synkad, slap: float, normalt: float) -> None:
    avvikelse = slap - normalt
    if abs(avvikelse) <= GRANS_AVVIKELSE:
        return
    s.flaggad = True
    s.kommentar = _lagg_till(
        s.kommentar,
        f"AVVIKELSE: tavlans ställning {slap:+.0f} s mot protokollets tid "
        f"(normalt {normalt:+.0f} s)",
    )
    if slap < -2:
        # Tavlan visade målet före protokollets tid. Då är protokollets tid för sen.
        s.videotid = max(s.videotid + avvikelse, 0.0)
        s.justerad = True
        s.kommentar = _lagg_till(s.kommentar, "protokollets tid verkar för sen, utgick från ställningsbytet")


def _forfina_med_jubel(
    s: Synkad,
    niva: Sequence[float],
    klocktid: float,
    byte: Optional[float],
    normalt: float,
) -> None:
    """Flyttar målet till jublets start, om ett tydligt jubel finns där målet bör ligga."""
    mitt, till = klocktid, klocktid + SOK_EFTER
    if byte is not None:
        if byte - klocktid < -2:  # protokollets tid är för sen: utgå från ställningsbytet
            mitt = byte - normalt
        till = min(mitt + SOK_EFTER, byte + 0.5)  # målet kommer före ställningsbytet
    jubel = jubelstart(niva, mitt - SOK_FORE, till)
    if jubel is None:
        s.kommentar = _lagg_till(s.kommentar, "inget tydligt jubel, tid från klockan")
        return
    s.videotid = max(jubel[0] + JUBEL_FORSKJUTNING, 0.0)
    s.justerad = True
    s.kommentar = _lagg_till(s.kommentar, "tid från publikljudet")


def _lagg_till(kommentar: str, mer: str) -> str:
    return f"{kommentar}; {mer}" if kommentar else mer
