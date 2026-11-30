"""Kopplar protokollets händelser till tidpunkter i videon.

Grunden är tavlans klocka. Ställningsbytena på tavlan används som kontroll, och för
mål förfinas tidpunkten med publikjublet i ljudspåret.

Så beter sig tavlan:
- Efter ett speluppehåll kan klockan ha gått några sekunder för långt och
  backar då när spelet återupptas. Samma klockvärde visas alltså två gånger.
  Händelser ligger vid första gången; för mål avgör ställningsbytet.
- Klockan kan hoppa framåt. Värden i hoppet räknas fram från tiden före.
- I paus visas andra halvlek med gammal klocka tills den nollställs.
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
        if sekund < self.lopp[0].klocka[0]:
            return [(self.lopp[0].tider[0], "klockvärdet saknas på tavlan")]
        if sekund - self.lopp[-1].klocka[-1] <= 3:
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


def bygg_halvlek(avlasningar: Sequence[Avlasning], nummer: int, langd: int) -> Optional[Halvlek]:
    prov = [
        (a.t, a.klocka)
        for a in avlasningar
        if a.halvlek == nummer and a.klocka is not None and a.klocka <= langd + 60
    ]
    # Halvleken börjar när klockan står nära noll. Det som visas före är pausens rester.
    forsta = next((i for i, (_, k) in enumerate(prov) if k < 60), 0)
    prov = _bekraftade(prov[forsta:])
    if len(prov) < 30:
        return None

    gar = next(((t, k) for t, k in prov if k >= 1), None)
    if gar is None:
        return None
    start = max(gar[0] - gar[1], 0.0) if gar[1] < 60 else prov[0][0]
    slut = next((t for t, k in prov if k >= langd), prov[-1][0])

    lopp: List[Lopp] = []
    for t, k in prov:
        if not lopp or k < lopp[-1].klocka[-1]:
            lopp.append(Lopp([t], [k]))
        elif k > lopp[-1].klocka[-1]:
            lopp[-1].tider.append(t)
            lopp[-1].klocka.append(k)
    return Halvlek(nummer, start, slut, lopp)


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


def stallningsbyten(avlasningar: Sequence[Avlasning]) -> Dict[Tuple[int, int, int], float]:
    """(halvlek, hemma, borta) -> videotid då ställningen först visades stadigt."""
    byten: Dict[Tuple[int, int, int], float] = {}
    forra, forsta, antal = None, 0.0, 0
    for a in avlasningar:
        if a.halvlek is None or a.hemma is None or a.borta is None:
            continue
        nyckel = (a.halvlek, a.hemma, a.borta)
        if nyckel != forra:
            forra, forsta, antal = nyckel, a.t, 0
        antal += 1
        if antal == BEKRAFTELSE:
            byten.setdefault(nyckel, forsta)
    return byten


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
            if byte is None:
                s.flaggad = True
                s.kommentar = _lagg_till(s.kommentar, "ställningen syns inte på tavlan")
            else:
                _kontrollera_mal(s, byte - klocktid, normalt)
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
