"""Matchhändelser från Profixios publika matchsida.

Händelserna ligger inbäddade i sidan. Sidan innehåller också en signerad länk;
den används inte, sparas inte och skrivs inte ut.
"""

import json
import re
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import List, Optional

SIDA = "https://www.profixio.com/app/lx/match/{}"
ANVANDARAGENT = "matchvideo/0.1"


@dataclass
class Handelse:
    id: int
    halvlek: int
    sekund: int  # matchklocka inom halvleken
    typ: str  # mal, 7m, 7m_miss, utvisning, rodkort, varning, timeout, period, ovrigt
    text: str
    sida: Optional[str] = None  # "hemma", "borta" eller None
    nummer: str = ""
    hemma: int = 0
    borta: int = 0
    sjumetersmal: bool = False
    klockslag: str = ""  # finns inte på den publika sidan
    spelare: str = ""  # fylls bara i när namn begärs
    kommentar: str = ""  # fri text från protokollet, bara när namn begärs


@dataclass
class Match:
    match_id: int
    halvlekslangd: int  # sekunder
    handelser: List[Handelse] = field(default_factory=list)


def _avkoda_js_strang(rå: str) -> str:
    """Tar bort ett lager escape-tecken ur en JavaScript-sträng."""
    return re.sub(
        r"\\u([0-9a-fA-F]{4})|\\(.)",
        lambda m: chr(int(m.group(1), 16)) if m.group(1) else m.group(2),
        rå,
        flags=re.S,
    )


def _typ(h: dict) -> str:
    namn = (h.get("name") or "").lower()
    if h.get("isGoal"):
        return "mal"
    if h.get("cls") == "period":
        return "period"
    if h.get("cls") == "timeout" or namn in ("timeout", "time-out"):
        return "timeout"
    if h.get("isRed"):
        return "rodkort"
    if h.get("isExpulsion"):
        return "utvisning"
    if h.get("isYellow"):
        return "varning"
    if "7-m" in namn and "miss" in namn:
        return "7m_miss"
    if "7-m" in namn:
        return "7m"
    return "ovrigt"


def tolka_data(data: dict, med_namn: bool = False) -> Match:
    """Gör om sidans inbäddade matchdata till en Match."""
    halvlek_min = int(data.get("periodLen") or 30)
    total_tid = bool(data.get("showsTotalTime", True))
    match = Match(int(data["kampId"]), halvlek_min * 60)

    for h in data.get("events", []):
        halvlek = int(h.get("period") or 0)
        delar = str(h.get("time") or "0:00").split(":")
        sekund = int(delar[0]) * 60 + int(delar[1])
        if total_tid and halvlek in (1, 2):
            sekund -= (halvlek - 1) * match.halvlekslangd
        text = h.get("omgangLabel") or (h.get("name") or "").replace("%%omgang%%", str(halvlek))
        match.handelser.append(
            Handelse(
                id=int(h["id"]),
                halvlek=halvlek,
                sekund=max(sekund, 0),
                typ=_typ(h),
                text=text,
                sida={"home": "hemma", "away": "borta"}.get(h.get("side")),
                nummer=str(h.get("playerNo") or ""),
                hemma=int(h.get("scoreH") or 0),
                borta=int(h.get("scoreA") or 0),
                sjumetersmal=bool(h.get("isGoal") and h.get("isPenalty")),
                spelare=(h.get("playerName") or "") if med_namn else "",
                kommentar=(h.get("comment") or "") if med_namn else "",
            )
        )
    match.handelser.sort(key=lambda h: (h.halvlek, h.sekund, h.id))
    return match


def tolka_sida(sida: str, med_namn: bool = False) -> Match:
    traff = re.search(r"matchLive\(JSON\.parse\('(.*?)'\)", sida, re.S)
    if not traff:
        raise ValueError("Hittade inga matchdata på sidan. Har Profixio ändrat sidans uppbyggnad?")
    data = json.loads(_avkoda_js_strang(traff.group(1)))
    data.pop("resyncUrl", None)
    return tolka_data(data, med_namn)


def hamta_sida(adress: str) -> str:
    """Hämtar en publik sida. Felmeddelandet innehåller aldrig frågesträngen."""
    forfragan = urllib.request.Request(adress, headers={"User-Agent": ANVANDARAGENT})
    try:
        with urllib.request.urlopen(forfragan, timeout=30) as svar:
            return svar.read().decode("utf-8", "replace")
    except urllib.error.URLError as fel:
        orsak = getattr(fel, "code", None) or fel.reason
        raise RuntimeError(f"Kunde inte hämta {adress.split('?')[0]}: {orsak}") from None


def hamta(match_id: int, med_namn: bool = False) -> Match:
    match = tolka_sida(hamta_sida(SIDA.format(int(match_id))), med_namn)
    if match.match_id != int(match_id):
        raise ValueError("Sidan gäller en annan match än den begärda.")
    return match


def spara(match: Match, sokvag: str) -> None:
    with open(sokvag, "w", encoding="utf-8") as fil:
        json.dump(asdict(match), fil, ensure_ascii=False, indent=1)


def las(sokvag: str, med_namn: bool = False) -> Match:
    with open(sokvag, encoding="utf-8") as fil:
        data = json.load(fil)
    handelser = [Handelse(**h) for h in data.pop("handelser")]
    if not med_namn:
        for h in handelser:
            h.spelare = h.kommentar = ""
    return Match(handelser=handelser, **data)
