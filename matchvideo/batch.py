"""Kör alla nedladdade matcher och skriver en sammanställning.

    python3 -m matchvideo.batch

Matchnummer sparas i data/matcher.csv och kan rättas för hand (sätt status "manuell").
Videofiler som inte är färdignedladdade hoppas över och tas med nästa gång.
"""

import argparse
import contextlib
import csv
import io
import json
import os
import re
import sys
from dataclasses import asdict, fields
from typing import Dict, List, Optional, Sequence

from . import cli, matcher

VIDEOKATALOG = "/mnt/datadisk2/solidsport"
DATAKATALOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def videonamn(videokatalog: str) -> List[str]:
    """Alla kända videofiler, nyast först: nedladdade och de som står i listan."""
    namn = set()
    if os.path.isdir(videokatalog):
        namn.update(f for f in os.listdir(videokatalog) if f.endswith(".mp4"))
    lista = os.path.join(videokatalog, "lista.tsv")
    if os.path.exists(lista):
        with open(lista, encoding="utf-8") as fil:
            # Bara filnamnet. Resten av raden är en signerad länk och läses inte in.
            namn.update(rad.partition("\t")[0].strip() for rad in fil)
    return sorted((n for n in namn if re.match(r"\d{4}-\d\d-\d\d_.+\.mp4$", n)), reverse=True)


def nedladdad(videokatalog: str, namn: str) -> bool:
    sokvag = os.path.join(videokatalog, namn)
    return os.path.isfile(sokvag) and not os.path.exists(sokvag + ".part")


def las_mappning(sokvag: str) -> Dict[str, matcher.Mappning]:
    if not os.path.exists(sokvag):
        return {}
    with open(sokvag, encoding="utf-8-sig", newline="") as fil:
        resultat = {}
        for rad in csv.DictReader(fil, delimiter=";"):
            rad["matchnummer"] = int(rad["matchnummer"]) if rad["matchnummer"] else None
            resultat[rad["videofil"]] = matcher.Mappning(**rad)
    return resultat


def skriv_mappning(sokvag: str, mappning: Dict[str, matcher.Mappning]) -> None:
    os.makedirs(os.path.dirname(sokvag), exist_ok=True)
    with open(sokvag, "w", encoding="utf-8-sig", newline="") as fil:
        skrivare = csv.DictWriter(
            fil, [f.name for f in fields(matcher.Mappning)], delimiter=";"
        )
        skrivare.writeheader()
        for namn in sorted(mappning, reverse=True):
            skrivare.writerow(asdict(mappning[namn]))


def mappa_alla(
    namn: Sequence[str], sokvag: str, a: argparse.Namespace
) -> Dict[str, matcher.Mappning]:
    mappning = las_mappning(sokvag)
    if not a.mappa_om and all(n in mappning for n in namn):
        return mappning
    print("Söker matchnummer på Profixio ...", flush=True)
    spelade = matcher.hamta_spelade(a.klubb_id, a.serielag)
    saknade = [n for n in namn if matcher.mappa(n, spelade, a.klubb).status != "hittad"]
    if saknade:
        spelade = matcher.komplettera(saknade, spelade, a.klubb)
    for n in namn:
        if n not in mappning or mappning[n].status != "manuell":
            mappning[n] = matcher.mappa(n, spelade, a.klubb)
    skriv_mappning(sokvag, mappning)
    return mappning


def kortnamn(lag: str) -> str:
    return re.sub(r"\s+(Damer|Dam|A-lag Damer|B-lag Damer)$", "", lag).strip()


def motstandare(m: matcher.Mappning, klubb: str) -> str:
    if m.motstandare:
        return kortnamn(m.motstandare)
    # Utan träff: filnamnet utan datum, id och det egna lagets namn.
    slug = m.videofil[11:].rsplit("_", 1)[0].split("-")
    return " ".join(o for o in slug if not (matcher.ord_i(o) & matcher.ord_i(klubb)))


def bearbeta_en(
    video: str, m: matcher.Mappning, a: argparse.Namespace
) -> cli.Rapport:
    argv = [video]
    if m.matchnummer:
        argv.append(str(m.matchnummer))
    argv += ["--utkatalog", a.utkatalog]
    if m.hemma and m.borta:
        argv += ["--lag", f"{kortnamn(m.hemma)},{kortnamn(m.borta)}"]
    logg = io.StringIO()
    try:
        with contextlib.redirect_stdout(logg):
            return cli.bearbeta(cli.argument(argv))
    finally:
        stam = os.path.join(a.utkatalog, os.path.splitext(os.path.basename(video))[0])
        with open(f"{stam}_korning.log", "w", encoding="utf-8") as fil:
            fil.write(logg.getvalue())


def sammanstallning(rader: Sequence[Dict[str, str]]) -> str:
    ut = ["| Datum | Motståndare | Händelser | Flaggade | Status |", "|---|---|--:|--:|---|"]
    for r in rader:
        ut.append(
            "| {datum} | {motstandare} | {handelser} | {flaggade} | {status} |".format(**r)
        )
    return "\n".join(ut) + "\n"


def argument(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python3 -m matchvideo.batch", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--videokatalog", default=VIDEOKATALOG)
    p.add_argument("--utkatalog", default=cli.STANDARD_UTKATALOG)
    p.add_argument("--datakatalog", default=DATAKATALOG)
    p.add_argument("--klubb", default="Skogås", help="ord i det egna lagets namn")
    p.add_argument("--klubb-id", type=int, default=26030, help="klubbens nummer på Profixio")
    p.add_argument("--serielag", type=lambda t: tuple(map(int, t.split("/"))), action="append",
                   default=None, metavar="SERIE/LAG",
                   help="lag som klubbsidan inte listar, t.ex. innevarande säsong")
    p.add_argument("--mappa-om", action="store_true", help="sök matchnummer på nytt")
    p.add_argument("--om", action="store_true", help="kör även matcher som redan är klara")
    a = p.parse_args(argv)
    if a.serielag is None:
        a.serielag = [(27985, 1594135)]  # innevarande säsong
    return a


def main(argv: Optional[Sequence[str]] = None) -> int:
    a = argument(argv)
    namn = videonamn(a.videokatalog)
    if not namn:
        print("Fel: hittar inga videofiler", file=sys.stderr)
        return 1
    os.makedirs(a.datakatalog, exist_ok=True)
    mappning = mappa_alla(namn, os.path.join(a.datakatalog, "matcher.csv"), a)

    korningsfil = os.path.join(a.datakatalog, "korningar.json")
    korningar: Dict[str, dict] = {}
    if os.path.exists(korningsfil):
        with open(korningsfil, encoding="utf-8") as fil:
            korningar = json.load(fil)

    rader = []
    for nummer, n in enumerate(namn, 1):
        m = mappning[n]
        rad = {"datum": m.datum, "motstandare": motstandare(m, a.klubb),
               "handelser": "", "flaggade": "", "status": ""}
        tidigare = korningar.get(n)
        if not nedladdad(a.videokatalog, n):
            rad["status"] = "inte nedladdad"
        elif tidigare and tidigare["matchnummer"] == m.matchnummer and not a.om:
            rad.update(tidigare["rad"])
        else:
            print(f"[{nummer}/{len(namn)}] {m.datum} {rad['motstandare']}", flush=True)
            try:
                rapport = bearbeta_en(os.path.join(a.videokatalog, n), m, a)
            except (OSError, RuntimeError, ValueError) as fel:
                rad["status"] = f"fel: {fel}"
            else:
                status = [rapport.status] + rapport.anmarkningar
                if m.matchnummer is None:
                    status.append(f"matchnummer {m.status}")
                rad.update(
                    handelser=str(rapport.handelser) if rapport.handelser else "",
                    flaggade=str(rapport.flaggade) if rapport.handelser else "",
                    status="; ".join(status),
                )
                korningar[n] = {"matchnummer": m.matchnummer, "rad": rad}
                with open(korningsfil, "w", encoding="utf-8") as fil:
                    json.dump(korningar, fil, ensure_ascii=False, indent=1)
            print(f"    {rad['status']}", flush=True)
        rader.append(rad)

    with open(os.path.join(a.datakatalog, "sammanstallning.md"), "w", encoding="utf-8") as fil:
        fil.write(sammanstallning(rader))
    print(sammanstallning(rader))
    return 0


if __name__ == "__main__":
    sys.exit(main())
