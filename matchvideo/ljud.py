"""Hittar publikjubel i ljudspåret.

Vid mål stiger ljudnivån tvärt. Starten på jublet ger målets tidpunkt noggrannare
än protokollets tid, som registreras olika snabbt från mål till mål.
"""

import array
import math
import subprocess
from typing import List, Optional, Sequence, Tuple

TAKT = 8000  # samplingsfrekvens
STEG = 0.1  # sekunder per nivåvärde
FONSTER = 10  # antal värden som jämförs före och efter
MINSTA_LYFT = 6.0  # dB


def nivaer(video: str) -> List[float]:
    """Ljudnivån i dB var tiondels sekund, i röstbandet. Tom lista om ljud saknas."""
    kommando = [
        "ffmpeg", "-v", "error", "-nostdin", "-i", video, "-map", "0:a:0?", "-vn",
        "-ac", "1", "-af", "highpass=f=300,lowpass=f=3000", "-ar", str(TAKT),
        "-f", "s16le", "pipe:1",
    ]
    prov_per_steg = int(TAKT * STEG)
    resultat: List[float] = []
    with subprocess.Popen(kommando, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        while True:
            block = process.stdout.read(prov_per_steg * 2)
            if len(block) < prov_per_steg * 2:
                break
            prov = array.array("h", block)
            effekt = sum(x * x for x in prov) / prov_per_steg
            resultat.append(10 * math.log10(effekt + 1))
    return resultat


def jubelstart(niva: Sequence[float], fran: float, till: float) -> Optional[Tuple[float, float]]:
    """(tid, lyft i dB) för den kraftigaste ljudökningen i intervallet, eller None."""
    forsta = max(round(fran / STEG), FONSTER)
    sista = min(round(till / STEG), len(niva) - FONSTER)
    basta: Optional[Tuple[float, float]] = None
    for i in range(forsta, sista + 1):
        lyft = (sum(niva[i : i + FONSTER]) - sum(niva[i - FONSTER : i])) / FONSTER
        if basta is None or lyft > basta[1]:
            basta = (i * STEG, lyft)
    return basta if basta is not None and basta[1] >= MINSTA_LYFT else None
