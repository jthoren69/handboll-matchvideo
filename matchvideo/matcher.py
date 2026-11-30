"""Hittar Profixios matchnummer för videofilerna utifrån datum och motståndare.

Klubbsidan listar lagen och varje lagsida listar lagets matcher med avsparkstid.
Bara publika sidor läses. Videofilens namn är ÅÅÅÅ-MM-DD_Hemmalag-Bortalag_id.mp4.
"""

import datetime as dt
import html
import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from . import profixio

KLUBBSIDA = "https://www.profixio.com/app/lx/clubs/{}?t=teams"
LAGSIDA = "https://www.profixio.com/app/leagueid{}/teams/{}"
PAUS = 1.0  # sekunder mellan hämtningar, för att inte belasta tjänsten

# Ord som inte säger vilket lag det är.
SKRAPORD = {
    "hk", "if", "ik", "sk", "bk", "hf", "hb", "fk", "damer", "dam", "herrar", "lag",
    "a", "b", "handboll", "handbollsklubb", "dm", "atg",
}


@dataclass(frozen=True)
class Spelad:
    matchnummer: int
    datum: str  # ÅÅÅÅ-MM-DD
    hemma: str
    borta: str
    serie: int = 0
    hemmaklubb: int = 0  # 0 om klubben inte framgår
    bortaklubb: int = 0


@dataclass
class Mappning:
    videofil: str
    datum: str
    matchnummer: Optional[int]
    hemma: str
    borta: str
    motstandare: str
    status: str  # "hittad", "osäker" eller "saknas"


_TAGG = re.compile(r"<[a-zA-Z/!](?:\"[^\"]*\"|'[^']*'|[^'\">])*>")


def _textrader(utsnitt: str) -> List[str]:
    return [r.strip() for r in html.unescape(_TAGG.sub("\n", utsnitt)).split("\n") if r.strip()]


def _utan_skript(sida: str) -> str:
    sida = re.sub(r"(?s)<(script|style|svg)\b.*?</\1>", " ", sida)
    return re.sub(r"(?s)<!--.*?-->", " ", sida)


def lag_ur_klubbsida(sida: str, tavling: str = r"(?i)dam") -> List[Tuple[int, int]]:
    """(serie, lag) för klubbens lag vars tävlingsnamn matchar tavling."""
    resultat = []
    for rad in re.findall(r"(?s)<tr\b.*?</tr>", _utan_skript(sida)):
        traff = re.search(r"leagueid(\d+)/teams/(\d+)", rad)
        if traff and re.search(tavling, " ".join(_textrader(rad)[1:])):
            par = (int(traff.group(1)), int(traff.group(2)))
            if par not in resultat:
                resultat.append(par)
    return resultat


def matcher_ur_lagsida(sida: str) -> List[Spelad]:
    delar = re.split(r'wire:key="listkamp_(\d+)"', _utan_skript(sida))
    resultat = []
    for nummer, utsnitt in zip(delar[1::2], delar[2::2]):
        tid = re.search(r"timestamp:\s*(\d{9,11})", utsnitt)
        # Delen börjar mitt i en tagg; hoppa till efter den.
        rader = _textrader(utsnitt[utsnitt.find(">") + 1 :])
        klockslag = next((i for i, r in enumerate(rader) if re.fullmatch(r"\d\d:\d\d", r)), None)
        if not tid or klockslag is None or klockslag + 2 >= len(rader):
            continue
        datum = dt.datetime.fromtimestamp(int(tid.group(1))).strftime("%Y-%m-%d")
        serie = re.search(r"leagueid(\d+)/match/" + nummer, utsnitt)
        klubbar = [int(k) for k in re.findall(r"logos/gklubb/(\d+)", utsnitt)]
        if len(klubbar) != 2:
            klubbar = [0, 0]
        resultat.append(
            Spelad(
                int(nummer), datum, rader[klockslag + 1], rader[klockslag + 2],
                int(serie.group(1)) if serie else 0, *klubbar,
            )
        )
    return resultat


def ord_i(namn: str) -> Set[str]:
    utan = unicodedata.normalize("NFKD", namn).encode("ascii", "ignore").decode().lower()
    return {o for o in re.split(r"[^a-z0-9]+", utan) if o and o not in SKRAPORD}


def tolka_filnamn(namn: str) -> Tuple[str, Set[str]]:
    traff = re.match(r"(\d{4}-\d\d-\d\d)_(.+)_[a-z0-9]+\.mp4$", namn)
    if not traff:
        raise ValueError(f"Okänt filnamn: {namn}")
    return traff.group(1), ord_i(traff.group(2))


def _likhet(filord: Set[str], lag: str) -> int:
    """Antal ord i lagnamnet som finns i filnamnet. Början av ett ord räcker."""
    return sum(
        any(o == f or (min(len(o), len(f)) >= 4 and (o.startswith(f) or f.startswith(o)))
            for f in filord)
        for o in ord_i(lag)
    )


def mappa(videofil: str, spelade: Iterable[Spelad], klubb: str) -> Mappning:
    """klubb är ett ord som finns i det egna lagets namn."""
    datum, filord = tolka_filnamn(videofil)
    egna = ord_i(klubb)
    motord = filord - egna
    kandidater: Dict[int, Tuple[int, Spelad, str]] = {}
    for m in spelade:
        if m.datum != datum:
            continue
        for eget, annat in ((m.hemma, m.borta), (m.borta, m.hemma)):
            if egna <= ord_i(eget):
                poang = _likhet(motord, annat)
                if m.matchnummer not in kandidater or poang > kandidater[m.matchnummer][0]:
                    kandidater[m.matchnummer] = (poang, m, annat)
    if not kandidater:
        return Mappning(videofil, datum, None, "", "", "", "saknas")
    ordnade = sorted(kandidater.values(), key=lambda k: -k[0])
    poang, m, motstandare = ordnade[0]
    entydig = poang > 0 and (len(ordnade) == 1 or ordnade[1][0] < poang)
    if not entydig:
        return Mappning(videofil, datum, None, "", "", "", "osäker")
    return Mappning(videofil, datum, m.matchnummer, m.hemma, m.borta, motstandare, "hittad")


def _hamta_lag(
    lag: Sequence[Tuple[int, int]],
    spelade: Dict[int, Spelad],
    hamta: Callable[[str], str],
    logg: Callable[[str], None],
) -> None:
    for nummer, (serie, lagid) in enumerate(lag, 1):
        time.sleep(PAUS)
        try:
            sida = hamta(LAGSIDA.format(serie, lagid))
        except RuntimeError as fel:
            logg(f"  {fel}")
            continue
        for m in matcher_ur_lagsida(sida):
            spelade[m.matchnummer] = m
        logg(f"  lag {nummer}/{len(lag)}: {len(spelade)} matcher hittills")


def hamta_spelade(
    klubb_id: int,
    extra_lag: Sequence[Tuple[int, int]] = (),
    hamta: Callable[[str], str] = profixio.hamta_sida,
    logg: Callable[[str], None] = print,
) -> List[Spelad]:
    lag = lag_ur_klubbsida(hamta(KLUBBSIDA.format(int(klubb_id))))
    lag += [par for par in extra_lag if par not in lag]
    spelade: Dict[int, Spelad] = {}
    _hamta_lag(lag, spelade, hamta, logg)
    return list(spelade.values())


def motstandarklubbar(videofil: str, spelade: Iterable[Spelad], klubb: str) -> Set[int]:
    """Klubbar vars lagnamn liknar motståndaren i filnamnet."""
    _, filord = tolka_filnamn(videofil)
    motord = filord - ord_i(klubb)
    poang: Dict[int, int] = {}
    for m in spelade:
        for namn, klubb_id in ((m.hemma, m.hemmaklubb), (m.borta, m.bortaklubb)):
            if klubb_id and not ord_i(klubb) <= ord_i(namn):
                poang[klubb_id] = max(poang.get(klubb_id, 0), _likhet(motord, namn))
    basta = max(poang.values(), default=0)
    return {k for k, p in poang.items() if p == basta and p > 0}


def _serier_kring(datum: str, spelade: Iterable[Spelad]) -> Optional[Tuple[int, int]]:
    """Serienumren som förekommer inom fyra månader från datum, med marginal."""
    mitt = dt.date.fromisoformat(datum)
    nara = [
        m.serie for m in spelade
        if m.serie and abs((dt.date.fromisoformat(m.datum) - mitt).days) <= 120
    ]
    return (min(nara) - 1500, max(nara) + 1500) if nara else None


def komplettera(
    saknade: Sequence[str],
    spelade: List[Spelad],
    klubb: str,
    hamta: Callable[[str], str] = profixio.hamta_sida,
    logg: Callable[[str], None] = print,
) -> List[Spelad]:
    """Söker matcher som klubbsidan inte ger, via motståndarklubbens lag samma säsong."""
    alla = {m.matchnummer: m for m in spelade}
    hamtade: Set[Tuple[int, int]] = set()
    klubbsidor: Dict[int, str] = {}
    for videofil in saknade:
        datum, _ = tolka_filnamn(videofil)
        grans = _serier_kring(datum, spelade)
        if grans is None:
            continue
        for klubb_id in sorted(motstandarklubbar(videofil, spelade, klubb)):
            if mappa(videofil, alla.values(), klubb).status == "hittad":
                break
            if klubb_id not in klubbsidor:
                time.sleep(PAUS)
                try:
                    klubbsidor[klubb_id] = hamta(KLUBBSIDA.format(klubb_id))
                except RuntimeError as fel:
                    logg(f"  {fel}")
                    continue
            lag = [
                par for par in lag_ur_klubbsida(klubbsidor[klubb_id])
                if grans[0] <= par[0] <= grans[1] and par not in hamtade
            ]
            hamtade.update(lag)
            _hamta_lag(lag, alla, hamta, logg)
    return list(alla.values())
