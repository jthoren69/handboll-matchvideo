"""Klipper ut halvlekarna och sätter ihop dem utan omkodning."""

import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple


@dataclass
class Del:
    start: float  # nyckelbildens tid i originalet
    slut: float
    klippt_start: float = 0.0  # delens början i den klippta filen
    langd: float = 0.0


def _kor(kommando: Sequence[str]) -> str:
    resultat = subprocess.run(kommando, capture_output=True, text=True)
    if resultat.returncode:
        raise RuntimeError(f"{kommando[0]} misslyckades: {resultat.stderr.strip()[-600:]}")
    return resultat.stdout


def langd(fil: str) -> float:
    return float(
        _kor(["ffprobe", "-v", "error", "-show_entries", "format=duration",
              "-of", "default=nw=1:nk=1", fil])
    )


def nyckelbild_fore(video: str, tid: float) -> float:
    """Tiden för sista nyckelbilden vid eller före tid. Klipp utan omkodning börjar där."""
    for tillbaka in (15, 120):
        fran = max(tid - tillbaka, 0.0)
        ut = _kor(["ffprobe", "-v", "error", "-select_streams", "v:0",
                   "-read_intervals", f"{fran}%{tid + 1}",
                   "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", video])
        nycklar = []
        for rad in ut.splitlines():
            delar = rad.split(",")
            if len(delar) >= 2 and "K" in delar[1] and delar[0] != "N/A":
                if float(delar[0]) <= tid:
                    nycklar.append(float(delar[0]))
        if nycklar:
            return max(nycklar)
    return 0.0


def planera(video: str, intervall: Sequence[Tuple[float, float]]) -> List[Del]:
    total = langd(video)
    delar: List[Del] = []
    for start, slut in intervall:
        slut = min(slut, total)
        start = nyckelbild_fore(video, max(start, 0.0))
        if delar and start <= delar[-1].slut:  # överlappande marginaler slås ihop
            delar[-1].slut = max(delar[-1].slut, slut)
        else:
            delar.append(Del(start, slut))
    return delar


def klipp_delar(video: str, delar: List[Del], mapp: str) -> List[str]:
    """Skriver en fil per del och fyller i delarnas läge i den klippta filen."""
    filer = []
    lage = 0.0
    for nummer, d in enumerate(delar, 1):
        fil = os.path.join(mapp, f"del{nummer}.mp4")
        # En millisekund in, så att avrundning inte backar till nyckelbilden före.
        _kor(["ffmpeg", "-v", "error", "-nostdin", "-y",
              "-ss", f"{d.start + 0.001:.6f}", "-i", video, "-t", f"{d.slut - d.start:.6f}",
              "-map", "0:v:0", "-map", "0:a?", "-c", "copy",
              "-avoid_negative_ts", "make_zero", fil])
        d.klippt_start = lage
        d.langd = langd(fil)
        lage += d.langd
        filer.append(fil)
    return filer


def klippt_tid(delar: Sequence[Del], original: float) -> Optional[float]:
    """Motsvarande tid i den klippta filen, eller None om tidpunkten klippts bort."""
    for d in delar:
        if d.start <= original <= d.slut:
            return d.klippt_start + (original - d.start)
    return None


def satt_ihop(filer: Sequence[str], kapitel: str, utfil: str) -> None:
    """Slår ihop delarna och lägger in kapitel (ffmetadata-text)."""
    mapp = os.path.dirname(filer[0])
    lista = os.path.join(mapp, "delar.txt")
    with open(lista, "w", encoding="utf-8") as f:
        for fil in filer:
            f.write(f"file '{os.path.basename(fil)}'\n")
    metadata = os.path.join(mapp, "kapitel.txt")
    with open(metadata, "w", encoding="utf-8") as f:
        f.write(kapitel)
    tillfallig = os.path.join(mapp, "klippt.mp4")
    _kor(["ffmpeg", "-v", "error", "-nostdin", "-y",
          "-f", "concat", "-safe", "0", "-i", lista, "-i", metadata,
          "-map", "0", "-map_metadata", "1", "-map_chapters", "1",
          "-c", "copy", "-movflags", "+faststart", tillfallig])
    os.replace(tillfallig, utfil)


def arbetsmapp(utkatalog: str) -> tempfile.TemporaryDirectory:
    return tempfile.TemporaryDirectory(prefix=".klipp-", dir=utkatalog)
