"""Läser den inbrända resultattavlan: ställning, klocka och halvlek.

Tavlan finns i två utföranden med fast plats i en bild på 1280 x 720: en list upptill
till vänster och en mindre, centrerad list. Listen till vänster har i äldre sändningar ett
annat typsnitt i klockan. Siffrorna jämförs med mallarna i mallar.py.
Inga externa bibliotek behövs, bara ffmpeg.
"""

import subprocess
from dataclasses import dataclass
from typing import Iterator, List, Optional, Sequence, Tuple

from .mallar import MALLAR, MALLAR_AELDRE_KLOCKA, MALLAR_SMA

UTSNITT_Y, UTSNITT_B, UTSNITT_H = 40, 360, 42
BILDSTORLEK = UTSNITT_B * UTSNITT_H

GLYF_B = 10
MAX_AVVIKELSE = 2.2  # medelavvikelse per punkt, skala 0-15
MINSTA_TRAFF = 0.05  # andel bilder med tavla för att ett utförande ska gälla


def _vektorer(mallar):
    return tuple(
        (siffra, tuple(int(c, 16) for rad in rader for c in rad)) for siffra, rader in mallar
    )


@dataclass(frozen=True)
class Utforande:
    namn: str
    x: int  # utsnittets vänsterkant
    hemma: Tuple[int, int]  # textrutor som (x0, x1) i videokoordinater
    borta: Tuple[int, int]
    klocka: Tuple[int, int]
    halvlek: Tuple[int, int]
    text_y: Tuple[int, int]
    glyfhojd: int
    mallar: tuple
    # Punkter som visar att tavlan finns i bild: (x, y, lägsta, högsta ljusvärde).
    kannetecken: Tuple[Tuple[int, int, int, int], ...]
    # Bakgrunden tas per kolumn när den tonar i sidled, annars för hela rutan.
    tonad: bool = False


VANSTER = Utforande(
    "vänster", x=60,
    hemma=(119, 153), borta=(160, 193), klocka=(262, 375), halvlek=(384, 415),
    text_y=(48, 76), glyfhojd=13,
    # Äldre sändningar har samma list men ett annat typsnitt i klockan.
    mallar=_vektorer(MALLAR + MALLAR_AELDRE_KLOCKA),
    kannetecken=((63, 45, 201, 255), (120, 45, 0, 59), (265, 45, 0, 59), (382, 45, 201, 255)),
)
MITTEN = Utforande(
    "mitten", x=455,
    hemma=(575, 602), borta=(613, 645), klocka=(698, 762), halvlek=(784, 800),
    text_y=(48, 74), glyfhojd=12, mallar=_vektorer(MALLAR_SMA),
    kannetecken=(
        (475, 52, 201, 255), (503, 52, 201, 255), (515, 50, 0, 89),
        (695, 48, 0, 119), (800, 52, 201, 255),
    ),
    tonad=True,
)
UTFORANDEN = (VANSTER, MITTEN)


@dataclass(frozen=True)
class Avlasning:
    """Det tavlan visar vid videotiden t. None betyder att fältet inte kunde läsas."""

    t: float
    halvlek: Optional[int] = None
    klocka: Optional[int] = None  # sekunder
    hemma: Optional[int] = None
    borta: Optional[int] = None


def _punkt(bild: bytes, u: Utforande, x: int, y: int) -> int:
    return bild[(y - UTSNITT_Y) * UTSNITT_B + (x - u.x)]


def tavla_syns(bild: bytes, u: Utforande = VANSTER) -> bool:
    return all(lagst <= _punkt(bild, u, x, y) <= hogst for x, y, lagst, hogst in u.kannetecken)


def _median(varden: Sequence[int]) -> int:
    return sorted(varden)[len(varden) // 2]


def _glyfer(
    bild: bytes, u: Utforande, ruta: Tuple[int, int], tonad: bool = False
) -> List[Tuple[int, List[List[int]]]]:
    """Delar en textruta i tecken. Returnerar (bredd, rader med kontrastvärden)."""
    x0, x1 = ruta
    y0, y1 = u.text_y
    varden = [[_punkt(bild, u, x, y) for x in range(x0, x1)] for y in range(y0, y1)]
    if tonad:
        bakgrund = [_median(kolumn) for kolumn in zip(*varden)]
    else:
        bakgrund = [_median([v for rad in varden for v in rad])] * (x1 - x0)
    kontrast = [[abs(v - b) for v, b in zip(rad, bakgrund)] for rad in varden]
    topp = max(max(rad) for rad in kontrast)
    if topp < 60:
        return []
    troskel = topp * 0.4

    resultat = []
    start = None
    bredd = x1 - x0
    for x in range(bredd + 1):
        tand = x < bredd and any(rad[x] > troskel for rad in kontrast)
        if tand and start is None:
            start = x
        elif not tand and start is not None:
            index = [i for i, r in enumerate(kontrast) if any(v > troskel for v in r[start:x])]
            utsnitt = [r[start:x] for r in kontrast[index[0] : index[-1] + 1]]
            resultat.append((x - start, utsnitt))
            start = None
    return resultat


def _siffra(glyf: Tuple[int, List[List[int]]], u: Utforande) -> Optional[str]:
    bredd, rader = glyf
    if not 3 <= bredd <= GLYF_B or abs(len(rader) - u.glyfhojd) > 1:
        return None
    topp = max(max(r) for r in rader)
    marginal = (GLYF_B - bredd) // 2
    vektor = [0] * (GLYF_B * u.glyfhojd)
    for y, rad in enumerate(rader[: u.glyfhojd]):
        for x, v in enumerate(rad):
            vektor[y * GLYF_B + marginal + x] = round(v * 15 / topp)
    avstand, siffra = min(
        (sum(abs(a - b) for a, b in zip(vektor, mall)), s) for s, mall in u.mallar
    )
    return siffra if avstand / len(vektor) <= MAX_AVVIKELSE else None


def _tal(glyfer, u: Utforande) -> Optional[int]:
    siffror = [_siffra(g, u) for g in glyfer]
    if not siffror or None in siffror:
        return None
    return int("".join(siffror))


def _klocka(glyfer, u: Utforande) -> Optional[int]:
    """Tolkar MM:SS. Mittersta tecknet ska vara det smala kolonet."""
    if len(glyfer) != 5 or glyfer[2][0] > 4:
        return None
    minuter = _tal(glyfer[0:2], u)
    sekunder = _tal(glyfer[3:5], u)
    if minuter is None or sekunder is None or sekunder > 59:
        return None
    return minuter * 60 + sekunder


def las_bild(bild: bytes, t: float, u: Utforande = VANSTER) -> Avlasning:
    if not tavla_syns(bild, u):
        return Avlasning(t)
    hemma = _glyfer(bild, u, u.hemma, u.tonad)
    borta = _glyfer(bild, u, u.borta, u.tonad)
    halvlek = _glyfer(bild, u, u.halvlek)
    return Avlasning(
        t,
        halvlek=_tal(halvlek, u) if len(halvlek) == 1 else None,
        klocka=_klocka(_glyfer(bild, u, u.klocka, u.tonad), u),
        hemma=_tal(hemma, u) if len(hemma) <= 2 else None,
        borta=_tal(borta, u) if len(borta) <= 2 else None,
    )


def las_video(
    video: str, u: Utforande = VANSTER, bilder_per_sekund: int = 2
) -> Iterator[Avlasning]:
    """Går igenom hela videon och läser tavlan. Videofilen öppnas bara för läsning."""
    filter_ = (
        # round=up: bild k visar videon vid (eller strax före) tiden k / frekvens.
        f"fps={bilder_per_sekund}:round=up,scale=1280:720,"
        f"crop={UTSNITT_B}:{UTSNITT_H}:{u.x}:{UTSNITT_Y},format=gray"
    )
    kommando = [
        "ffmpeg", "-v", "error", "-nostdin", "-i", video,
        "-an", "-sn", "-vf", filter_, "-f", "rawvideo", "pipe:1",
    ]
    with subprocess.Popen(kommando, stdout=subprocess.PIPE) as process:
        nummer = 0
        while True:
            bild = process.stdout.read(BILDSTORLEK)
            if len(bild) < BILDSTORLEK:
                break
            yield las_bild(bild, nummer / bilder_per_sekund, u)
            nummer += 1
    if process.returncode:
        raise RuntimeError(f"ffmpeg avslutades med kod {process.returncode}")


def las_alla_utforanden(video: str) -> List[Avlasning]:
    """Prövar utförandena i tur och ordning. Videon läses en gång per prövat utförande."""
    forsta: List[Avlasning] = []
    for u in UTFORANDEN:
        avlasningar = list(las_video(video, u))
        if sum(a.klocka is not None for a in avlasningar) > MINSTA_TRAFF * len(avlasningar):
            return avlasningar
        forsta = forsta or avlasningar
    return forsta
