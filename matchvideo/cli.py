"""Kommandoraden: videofil + Profixio-match -> klippt fil, kapitel, srt, CSV och XML."""

import argparse
import json
import os
import sys
from dataclasses import asdict
from typing import Dict, List, Optional, Sequence

from . import klipp, ljud, profixio, synk, tavla, utdata

STANDARD_UTKATALOG = "/mnt/datadisk2/solidsport/output"
CACHEVERSION = 1


def tolka_tid(text: str) -> float:
    """'214', '3:34' eller '1:02:03.5' -> sekunder."""
    sekunder = 0.0
    for delen in text.split(":"):
        sekunder = sekunder * 60 + float(delen)
    return sekunder


def tolka_referens(text: str):
    try:
        halvlek, tid = text.split("=", 1)
        return int(halvlek), tolka_tid(tid)
    except ValueError:
        raise argparse.ArgumentTypeError("ange HALVLEK=VIDEOTID, t.ex. 1=3:34") from None


def tolka_lag(text: str):
    delar = [d.strip() for d in text.split(",")]
    if len(delar) != 2 or not all(delar):
        raise argparse.ArgumentTypeError("ange HEMMA,BORTA, t.ex. AAA,BBB")
    return delar[0], delar[1]


def argument(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python3 -m matchvideo", description=__doc__)
    p.add_argument("video", help="videofil från Solidsport (läses bara)")
    p.add_argument("match", type=int, help="Profixios matchnummer")
    p.add_argument("--utkatalog", default=STANDARD_UTKATALOG)
    p.add_argument("--lag", type=tolka_lag, default=("Hemma", "Borta"),
                   help="lagförkortningar HEMMA,BORTA")
    p.add_argument("--marginal", type=float, default=30.0,
                   help="sekunder före och efter varje halvlek (standard 30)")
    p.add_argument("--forskjutning", type=float, default=synk.STANDARD_FORSKJUTNING,
                   help="sekunder som läggs till tavlans klocktid (standard %(default)s)")
    p.add_argument("--referens", type=tolka_referens, action="append", default=[],
                   metavar="HALVLEK=VIDEOTID",
                   help="reserv: videotid för halvlekens första mål, i stället för tavlan")
    p.add_argument("--utan-ljud", action="store_true",
                   help="förfina inte måltiderna med publikjublet")
    p.add_argument("--handelser", help="läs händelser från sparad JSON i stället för Profixio")
    p.add_argument("--namn", action="store_true", help="ta med spelarnamn i den lokala CSV-filen")
    p.add_argument("--las-om", action="store_true", help="läs av tavlan igen även om cache finns")
    p.add_argument("--utan-video", action="store_true",
                   help="skriv om textfilerna utan att skriva den klippta videon")
    return p.parse_args(argv)


def las_tavlan(video: str, cache: str, las_om: bool) -> List[tavla.Avlasning]:
    info = os.stat(video)
    nyckel = [CACHEVERSION, os.path.basename(video), info.st_size, int(info.st_mtime)]
    if not las_om and os.path.exists(cache):
        with open(cache, encoding="utf-8") as fil:
            sparad = json.load(fil)
        if sparad.get("nyckel") == nyckel:
            print("Tavlan: återanvänder tidigare avläsning")
            return [tavla.Avlasning(**a) for a in sparad["avlasningar"]]
    print("Tavlan: läser av videon (någon minut) ...", flush=True)
    avlasningar = list(tavla.las_video(video))
    with open(cache, "w", encoding="utf-8") as fil:
        json.dump({"nyckel": nyckel, "avlasningar": [asdict(a) for a in avlasningar]}, fil)
    return avlasningar


def kor(a: argparse.Namespace) -> int:
    video = os.path.realpath(a.video)
    if not os.path.isfile(video):
        raise FileNotFoundError(f"Videofilen finns inte: {a.video}")
    utkatalog = os.path.realpath(a.utkatalog)
    if utkatalog == os.path.dirname(video):
        raise ValueError("Utkatalogen får inte vara samma katalog som videofilen.")
    os.makedirs(utkatalog, exist_ok=True)
    stam = os.path.join(utkatalog, os.path.splitext(os.path.basename(video))[0])

    if a.handelser:
        match = profixio.las(a.handelser, a.namn)
        if match.match_id != a.match:
            raise ValueError("Händelsefilen gäller en annan match.")
    else:
        match = profixio.hamta(a.match, a.namn)
        profixio.spara(match, f"{stam}_handelser.json")
    print(f"Protokoll: {len(match.handelser)} händelser")

    referenser = dict(a.referens)
    avlasningar = las_tavlan(video, f"{stam}_tavla.json", a.las_om)
    lasta = sum(x.klocka is not None for x in avlasningar)
    print(f"Tavlan: klockan läst i {lasta} av {len(avlasningar)} bilder")

    halvlekar: Dict[int, synk.Halvlek] = {}
    for nummer in (1, 2):
        if nummer in referenser:
            halvlekar[nummer] = synk.manuell_halvlek(match, nummer, referenser[nummer])
            continue
        halvlek = synk.bygg_halvlek(avlasningar, nummer, match.halvlekslangd)
        if halvlek is None:
            raise RuntimeError(
                f"Kunde inte synka halvlek {nummer} mot tavlan. "
                f"Ange --referens {nummer}=VIDEOTID (videotid för halvlekens första mål)."
            )
        halvlekar[nummer] = halvlek

    niva = [] if a.utan_ljud else ljud.nivaer(video)
    if not niva and not a.utan_ljud:
        print("Ljud: inget ljudspår kunde läsas, måltiderna tas från klockan")
    synkade = synk.synka(
        match, halvlekar, synk.stallningsbyten(avlasningar), a.forskjutning, niva
    )

    intervall = []
    for nummer, h in sorted(halvlekar.items()):
        slut = h.slut
        if h.referens is not None:  # utan tavla är speluppehållen okända: ta till i slutet
            slut += 10 * 60
            if nummer + 1 in halvlekar:
                slut = min(slut, halvlekar[nummer + 1].start - a.marginal)
        intervall.append((h.start - a.marginal, slut + a.marginal))
        print(f"Halvlek {nummer}: {utdata.tidtext(h.start, 0)} – {utdata.tidtext(h.slut, 0)}"
              + (" (manuell referens)" if h.referens is not None else ""))
    delar = klipp.planera(video, intervall)
    starter = [(n, h.start) for n, h in sorted(halvlekar.items())]

    utfil = f"{stam}_klippt.mp4"
    with klipp.arbetsmapp(utkatalog) as mapp:
        filer = klipp.klipp_delar(video, delar, mapp)
        total = sum(d.langd for d in delar)
        kapitel = utdata.kapitellista(synkade, delar, starter, a.lag)
        if not a.utan_video:
            klipp.satt_ihop(filer, utdata.kapitelmetadata(kapitel, total), utfil)

    with open(f"{stam}_klippt.srt", "w", encoding="utf-8") as fil:
        fil.write(utdata.srt(synkade, delar, a.lag))
    utdata.skriv_csv(f"{stam}_protokoll.csv", synkade, delar, a.lag, match.halvlekslangd, a.namn)
    utdata.skriv_xml(f"{stam}_klippt.xml", synkade, delar, a.lag, total)

    flaggade = [s for s in synkade if s.flaggad]
    print(f"Klippt längd: {utdata.tidtext(total, 0)}, {len(kapitel)} kapitel")
    print(f"Flaggade händelser (se kommentar i CSV): {len(flaggade)}")
    for s in flaggade:
        print(f"  H{s.handelse.halvlek} {utdata.matchtid(s, match.halvlekslangd)} "
              f"{utdata.etikett(s)}: {s.kommentar}")
    print(f"Utdata: {stam}_*")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        return kor(argument(argv))
    except (OSError, RuntimeError, ValueError) as fel:
        print(f"Fel: {fel}", file=sys.stderr)
        return 1
