"""Läser den inbrända resultattavlan: ställning, klocka och halvlek.

Tavlan ligger på en fast plats i en bild på 1280 x 720. Siffrorna jämförs med
mallarna i mallar.py. Inga externa bibliotek behövs, bara ffmpeg.
"""

import subprocess
from dataclasses import dataclass
from typing import Iterator, List, Optional, Tuple

from .mallar import MALLAR

# Utsnittet som ffmpeg plockar ut (koordinater i 1280 x 720).
UTSNITT_X, UTSNITT_Y, UTSNITT_B, UTSNITT_H = 60, 40, 360, 42
BILDSTORLEK = UTSNITT_B * UTSNITT_H

# Textrutor som (x0, x1) i videokoordinater, gemensam höjd.
RUTA_HEMMA = (119, 153)
RUTA_BORTA = (160, 193)
RUTA_KLOCKA = (262, 375)
RUTA_HALVLEK = (384, 415)
TEXT_Y = (48, 76)

# Punkter som visar att tavlan finns i bild: (x, y, ljus).
KANNETECKEN = ((63, 45, True), (120, 45, False), (265, 45, False), (382, 45, True))

GLYF_B, GLYF_H = 10, 13
MAX_AVVIKELSE = 2.2  # medelavvikelse per punkt, skala 0-15

_MALLVEKTORER = tuple(
    (siffra, tuple(int(c, 16) for rad in rader for c in rad)) for siffra, rader in MALLAR
)


@dataclass(frozen=True)
class Avlasning:
    """Det tavlan visar vid videotiden t. None betyder att fältet inte kunde läsas."""

    t: float
    halvlek: Optional[int] = None
    klocka: Optional[int] = None  # sekunder
    hemma: Optional[int] = None
    borta: Optional[int] = None


def _punkt(bild: bytes, x: int, y: int) -> int:
    return bild[(y - UTSNITT_Y) * UTSNITT_B + (x - UTSNITT_X)]


def tavla_syns(bild: bytes) -> bool:
    return all(
        _punkt(bild, x, y) > 200 if ljus else _punkt(bild, x, y) < 60
        for x, y, ljus in KANNETECKEN
    )


def _glyfer(bild: bytes, ruta: Tuple[int, int]) -> List[Tuple[int, List[List[int]]]]:
    """Delar en textruta i tecken. Returnerar (bredd, rader med kontrastvärden)."""
    x0, x1 = ruta
    y0, y1 = TEXT_Y
    varden = [[_punkt(bild, x, y) for x in range(x0, x1)] for y in range(y0, y1)]
    plana = sorted(v for rad in varden for v in rad)
    bakgrund = plana[len(plana) // 2]
    kontrast = [[abs(v - bakgrund) for v in rad] for rad in varden]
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


def _siffra(glyf: Tuple[int, List[List[int]]]) -> Optional[str]:
    bredd, rader = glyf
    if not 4 <= bredd <= GLYF_B or abs(len(rader) - GLYF_H) > 1:
        return None
    topp = max(max(r) for r in rader)
    marginal = (GLYF_B - bredd) // 2
    vektor = [0] * (GLYF_B * GLYF_H)
    for y, rad in enumerate(rader[:GLYF_H]):
        for x, v in enumerate(rad):
            vektor[y * GLYF_B + marginal + x] = round(v * 15 / topp)
    avstand, siffra = min(
        (sum(abs(a - b) for a, b in zip(vektor, mall)), s) for s, mall in _MALLVEKTORER
    )
    return siffra if avstand / len(vektor) <= MAX_AVVIKELSE else None


def _tal(glyfer) -> Optional[int]:
    siffror = [_siffra(g) for g in glyfer]
    if not siffror or None in siffror:
        return None
    return int("".join(siffror))


def _klocka(glyfer) -> Optional[int]:
    """Tolkar MM:SS. Mittersta tecknet ska vara det smala kolonet."""
    if len(glyfer) != 5 or glyfer[2][0] > 4:
        return None
    minuter = _tal(glyfer[0:2])
    sekunder = _tal(glyfer[3:5])
    if minuter is None or sekunder is None or sekunder > 59:
        return None
    return minuter * 60 + sekunder


def las_bild(bild: bytes, t: float) -> Avlasning:
    if not tavla_syns(bild):
        return Avlasning(t)
    hemma = _glyfer(bild, RUTA_HEMMA)
    borta = _glyfer(bild, RUTA_BORTA)
    halvlek = _glyfer(bild, RUTA_HALVLEK)
    return Avlasning(
        t,
        halvlek=_tal(halvlek) if len(halvlek) == 1 else None,
        klocka=_klocka(_glyfer(bild, RUTA_KLOCKA)),
        hemma=_tal(hemma) if len(hemma) <= 2 else None,
        borta=_tal(borta) if len(borta) <= 2 else None,
    )


def las_video(video: str, bilder_per_sekund: int = 2) -> Iterator[Avlasning]:
    """Går igenom hela videon och läser tavlan. Videofilen öppnas bara för läsning."""
    filter_ = (
        # round=up: bild k visar videon vid (eller strax före) tiden k / frekvens.
        f"fps={bilder_per_sekund}:round=up,scale=1280:720,"
        f"crop={UTSNITT_B}:{UTSNITT_H}:{UTSNITT_X}:{UTSNITT_Y},format=gray"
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
            yield las_bild(bild, nummer / bilder_per_sekund)
            nummer += 1
    if process.returncode:
        raise RuntimeError(f"ffmpeg avslutades med kod {process.returncode}")
