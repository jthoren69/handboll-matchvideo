"""Nyckeltal per lag och halvlek (kravspec 8.1), som Markdown och HTML.

Bara lag- och zonnivå. Inga riktvärden anges (öppen fråga 5).
"""

import html
from statistics import mean, median
from typing import List, Optional, Sequence, Tuple

from .anfall import MOTSATT, Anfall

SKOTT = ("mal", "raddning", "utanfor", "miss_7m")
LAG = ("vi", "mot")
Block = Tuple  # ("h", nivå, text), ("p", text), ("t", huvud, rader) eller ("l", punkter)


def andel(del_: int, helhet: int) -> str:
    return f"{100 * del_ / helhet:.0f} % ({del_}/{helhet})" if helhet else "–"


def rakna(anfall: Sequence[Anfall], lag: str, halvlek: Optional[int] = None) -> dict:
    urval = [a for a in anfall if halvlek is None or a.halvlek == halvlek]
    egna = [a for a in urval if a.lag == lag]
    andras = [a for a in urval if a.lag == MOTSATT[lag]]

    def antal(lista, *resultat):
        return sum(a.resultat in resultat for a in lista)

    langder = [a.langd for a in egna if a.langd is not None]
    return {
        "anfall": len(egna),
        "ur_protokollet": sum(a.kalla == "protokoll" for a in egna),
        "mal": antal(egna, "mal"),
        "skott": antal(egna, *SKOTT),
        "raddade": antal(egna, "raddning"),
        "utanfor": antal(egna, "utanfor"),
        "tekniska_fel": antal(egna, "tekniskt_fel"),
        "utan_utfall": sum(a.resultat is None for a in egna),
        # Egna målvaktens räddningar mot motståndarens skott på mål.
        "raddningar": antal(andras, "raddning"),
        "skott_pa_mal_mot": antal(andras, "raddning", "mal"),
        "langd_median": median(langder) if langder else None,
        "langd_medel": mean(langder) if langder else None,
    }


def _huvudtabell(anfall: Sequence[Anfall], lag: str, tagget: bool) -> Block:
    kolumner = [rakna(anfall, lag, h) for h in (None, 1, 2)]

    def rad(namn, text, kraver_taggning=False):
        return [namn] + [text(k) if tagget or not kraver_taggning else "–" for k in kolumner]

    sek = lambda v: "–" if v is None else f"{v:.0f} s"
    return ("t", ["", "Totalt", "Halvlek 1", "Halvlek 2"], [
        rad("Anfall", lambda k: str(k["anfall"]), True),
        rad("… varav mål utan taggat anfall", lambda k: str(k["ur_protokollet"]), True),
        rad("Mål", lambda k: str(k["mal"])),
        rad("Anfallseffektivitet", lambda k: andel(k["mal"], k["anfall"]), True),
        rad("Avslut", lambda k: str(k["skott"]), True),
        rad("Skotteffektivitet", lambda k: andel(k["mal"], k["skott"]), True),
        rad("Räddade skott", lambda k: str(k["raddade"]), True),
        rad("Utanför / stolpe / täckt", lambda k: str(k["utanfor"]), True),
        rad("Räddningsprocent (egen målvakt)", lambda k: andel(k["raddningar"], k["skott_pa_mal_mot"]), True),
        rad("Tekniska fel", lambda k: str(k["tekniska_fel"]), True),
        rad("Tekniska fel av anfallen", lambda k: andel(k["tekniska_fel"], k["anfall"]), True),
        rad("Anfallslängd, median", lambda k: sek(k["langd_median"]), True),
        rad("Anfallslängd, medel", lambda k: sek(k["langd_medel"]), True),
        rad("Anfall utan utfall", lambda k: str(k["utan_utfall"]), True),
    ])


def _zontabell(anfall: Sequence[Anfall], zoner: dict, namn: dict) -> Block:
    rader = []
    for zon, zonnamn in list(zoner.items()) + [(None, "Utan zon")]:
        rad = [zonnamn]
        for lag in LAG:
            skott = [a for a in anfall if a.lag == lag and a.resultat in SKOTT and a.zon == zon]
            rad.append(andel(sum(a.resultat == "mal" for a in skott), len(skott)))
        rader.append(rad)
    return ("t", ["Zon (mål / avslut)", namn["vi"], namn["mot"]], rader)


def _spelformstabell(anfall: Sequence[Anfall], namn: dict) -> Block:
    rader = []
    for text, villkor in (("Övertal", lambda e, m: e > m), ("Lika många", lambda e, m: e == m),
                          ("Undertal", lambda e, m: e < m)):
        rad = [text]
        for lag in LAG:
            urval = [a for a in anfall if a.lag == lag and villkor(
                *(a.spelare if lag == "vi" else a.spelare[::-1]))]
            rad.append(andel(sum(a.resultat == "mal" for a in urval), len(urval)))
        rader.append(rad)
    return ("t", ["Spelform (mål / anfall)", namn["vi"], namn["mot"]], rader)


def rapport(rubrik: str, anfall: Sequence[Anfall], zoner: dict, namn: dict,
            kvalitet: Sequence[Block]) -> List[Block]:
    """namn: {'vi': förkortning, 'mot': förkortning}. kvalitet läggs sist."""
    visat = {lag: f"{lag.upper()} ({namn[lag]})" for lag in LAG}
    tagget = any(a.kalla == "app" for a in anfall)
    block: List[Block] = [("h", 1, rubrik)]
    if not tagget:
        block.append(("p", "Inga taggade anfall finns. Bara protokollets mål redovisas; "
                           "anfallsmått kräver taggar från appen."))
    for lag in LAG:
        block += [("h", 2, visat[lag]), _huvudtabell(anfall, lag, tagget)]
    if tagget:
        block += [("h", 2, "Avslut per zon"), _zontabell(anfall, zoner, visat),
                  ("h", 2, "Över- och undertal"), _spelformstabell(anfall, visat)]
    return block + list(kvalitet)


def markdown(block: Sequence[Block]) -> str:
    def cell(x):
        return str(x).replace("|", "\\|").replace("\n", " ")

    ut = []
    for b in block:
        if b[0] == "h":
            ut.append(f"{'#' * b[1]} {cell(b[2])}")
        elif b[0] == "p":
            ut.append(cell(b[1]))
        elif b[0] == "l":
            ut.append("\n".join(f"- {cell(x)}" for x in b[1]))
        else:
            rader = [b[1], ["---"] * len(b[1])] + list(b[2])
            ut.append("\n".join("| " + " | ".join(cell(c) for c in r) + " |" for r in rader))
    return "\n\n".join(ut) + "\n"


_STIL = """body{font:15px/1.45 system-ui,sans-serif;max-width:52rem;margin:1.5rem auto;padding:0 1rem;color:#16181b;background:#fff}
h1{font-size:1.4rem}h2{font-size:1.15rem;margin-top:1.8rem}table{border-collapse:collapse;width:100%}
th,td{border:1px solid #ced4da;padding:.3rem .55rem;text-align:right}th{background:#f1f3f5}
td:first-child,th:first-child{text-align:left}.rulla{overflow-x:auto}
@media(prefers-color-scheme:dark){body{color:#f1f3f5;background:#111418}th{background:#212529}th,td{border-color:#495057}}"""


def som_html(titel: str, block: Sequence[Block]) -> str:
    e = lambda x: html.escape(str(x))
    ut = [f'<!doctype html><html lang="sv"><head><meta charset="utf-8">'
          f'<meta name="viewport" content="width=device-width,initial-scale=1">'
          f"<title>{e(titel)}</title><style>{_STIL}</style></head><body>"]
    for b in block:
        if b[0] == "h":
            ut.append(f"<h{b[1]}>{e(b[2])}</h{b[1]}>")
        elif b[0] == "p":
            ut.append(f"<p>{e(b[1])}</p>")
        elif b[0] == "l":
            ut.append("<ul>" + "".join(f"<li>{e(x)}</li>" for x in b[1]) + "</ul>")
        else:
            huvud = "".join(f"<th>{e(c)}</th>" for c in b[1])
            rader = "".join("<tr>" + "".join(f"<td>{e(c)}</td>" for c in r) + "</tr>" for r in b[2])
            ut.append(f'<div class="rulla"><table><tr>{huvud}</tr>{rader}</table></div>')
    return "\n".join(ut) + "\n</body></html>\n"
