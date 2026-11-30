"""Inläsning för sammanläsningen: kodschema, arbetsprotokoll och appens exportfiler.

Bara kända fält läses in. Spelarnamn och fri text ur protokollet följer aldrig med
(kravspec 7.4).
"""

import csv
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

FORMAT = "handboll-taggar"
SCHEMAVERSION = 1
SCHEMAFIL = Path(__file__).resolve().parent.parent / "app" / "kodschema.json"

# Verktygets egna synkkommentarer (synk.py). True: händelsen behöver kontrolleras.
SYNKKOMMENTARER = (
    (r"ingen synk för halvleken", True),
    (r"klockvärdet syns inte på tavlan", True),
    (r"klockvärdet saknas på tavlan", True),
    (r"klockan hoppade på tavlan", True),
    (r"klockan visade tiden två gånger, första tillfället valt", True),
    (r"ställningen syns inte på tavlan", True),
    (r"AVVIKELSE: tavlans ställning [+-]?\d+ s mot protokollets tid \(normalt [+-]?\d+ s\)", True),
    (r"protokollets tid verkar för sen, utgick från ställningsbytet", False),
    (r"inget tydligt jubel, tid från klockan", False),
    (r"tid från publikljudet", False),
    (r"manuell referens", False),
)
TYPER = {
    "Mål": "mal", "7-m mål": "7m_mal", "Tilldömd 7-m": "7m", "7-m miss": "7m_miss",
    "Utvisning": "utvisning", "Rött kort": "rodkort", "Varning": "varning", "Time-out": "timeout",
}
MALTYPER = ("mal", "7m_mal")


@dataclass
class Kodschema:
    id: str
    version: int
    koder: Dict[str, dict]
    zoner: Dict[str, str]  # id -> namn, även zoner som bara finns i protokollet
    fore: float
    efter: float
    kortaste_autoanfall: float

    def namn(self, kod: str) -> str:
        return self.koder.get(kod, {}).get("namn", kod)


def las_schema(fil: Path = SCHEMAFIL) -> Kodschema:
    data = json.loads(Path(fil).read_text(encoding="utf-8"))
    fonster = data.get("fonster", {})
    return Kodschema(
        data["id"], data["version"],
        {k["id"]: k for k in data["koder"]},
        {z["id"]: z["namn"] for z in data["zoner"] + data.get("zoner_ur_protokoll", [])},
        fonster.get("fore_s", 6), fonster.get("efter_s", 2),
        data.get("kortaste_autoanfall_s", 5),
    )


def klockslag(text: object) -> Optional[float]:
    """ISO 8601 till sekunder sedan 1970. Tid utan zon tolkas som UTC. None om det inte går."""
    if not isinstance(text, str) or not text:
        return None
    try:
        t = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


@dataclass
class Protokollrad:
    id: int
    halvlek: int
    matchsek: int  # total matchtid
    typ: str
    handelse: str
    lag: str  # förkortning
    nummer: str
    stallning: Tuple[int, int]
    original: Optional[float]  # videotid
    klippt: Optional[float]
    klockslag: Optional[float]
    flaggad: bool
    orsak: str
    justerad: bool = False


def _videotid(text: str) -> Optional[float]:
    m = re.fullmatch(r"(\d+):(\d\d):(\d\d(?:\.\d+)?)", text or "")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else None


def _kommentar(text: str) -> Tuple[str, bool]:
    delar, flaggad = [], False
    for del_ in (text or "").split("; "):
        for monster, flagga in SYNKKOMMENTARER:
            if re.fullmatch(monster, del_):
                delar.append(del_)
                flaggad = flaggad or flagga
                break
    return "; ".join(delar), flaggad


def _typ(namn: str) -> str:
    return TYPER.get(namn) or ("period" if re.search("halvlek|matchen", namn, re.I) else "ovrigt")


def las_protokoll(fil: str) -> List[Protokollrad]:
    with open(fil, encoding="utf-8-sig", newline="") as f:
        lasare = csv.DictReader(f, delimiter=";")
        saknas = {"handelse_id", "halvlek", "matchtid", "handelse", "videotid_original",
                  "videotid_klippt"} - set(lasare.fieldnames or ())
        if saknas:
            raise ValueError(f"{fil} är inget arbetsprotokoll (saknar {', '.join(sorted(saknas))}).")
        rader = []
        for r in lasare:
            orsak, flaggad = _kommentar(r.get("kommentar", ""))
            minuter, sekunder = r["matchtid"].split(":")
            hemma, borta = (r.get("stallning") or "0-0").split("-")
            original = _videotid(r["videotid_original"])
            nummer = r.get("trojnummer", "")
            rader.append(Protokollrad(
                int(r["handelse_id"]), int(r["halvlek"]), int(minuter) * 60 + int(sekunder),
                _typ(r["handelse"]), r["handelse"],
                r.get("lag", ""), nummer if re.fullmatch(r"\d{1,3}", nummer) else "",
                (int(hemma), int(borta)), original, _videotid(r["videotid_klippt"]),
                klockslag(r.get("klockslag")), flaggad or original is None, orsak,
                r.get("justerad") == "ja",
            ))
    return rader


def hemmalag(rader: List[Protokollrad]) -> Optional[str]:
    """Hemmalaget är det lag vars mål höjer den första siffran i ställningen."""
    roster: Dict[str, int] = {}
    forra = (0, 0)
    for r in sorted(rader, key=lambda r: (r.halvlek, r.matchsek, r.id)):
        if r.typ not in MALTYPER or not r.lag:
            continue
        hemma = r.stallning == (forra[0] + 1, forra[1])
        if hemma or r.stallning == (forra[0], forra[1] + 1):
            roster[r.lag] = roster.get(r.lag, 0) + (1 if hemma else -1)
        forra = r.stallning
    bast = max(roster.items(), key=lambda p: p[1], default=None)
    return bast[0] if bast and bast[1] > 0 else None


@dataclass
class Tagg:
    id: str
    kod: str
    grupp: str = ""
    lag: Optional[str] = None
    lag_manuell: bool = False
    start: Optional[float] = None  # videotid; vid sammanläsning i originalfilen
    slut: Optional[float] = None
    klockslag: Optional[float] = None
    zon: Optional[str] = None
    text: str = ""
    kalla: str = "app"
    ursprung_lage: Optional[str] = None
    handelse_id: Optional[int] = None
    start_manuell: bool = False
    borttagen: bool = False
    skapad: str = ""
    andrad: str = ""
    status: Optional[str] = None  # oklar, kontrollerad eller rattad


@dataclass
class Export:
    fil: str
    session: str
    lage: str
    tidsbas: str
    match: dict
    videotyp: str
    klockavvikelse: float  # sekunder att lägga till klockslagen
    taggar: List[Tagg] = field(default_factory=list)


def _tal(x: object) -> Optional[float]:
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _tagg(d: dict) -> Tagg:
    emp = d.get("emp") or {}
    kontroll = d.get("kontroll") or {}
    ursprung = d.get("ursprung") or {}
    return Tagg(
        str(d["id"]), str(d["kod"]), str(d.get("grupp") or ""),
        d.get("lag") if d.get("lag") in ("vi", "mot") else None,
        d.get("lag_manuell") is True, _tal(d.get("start")), _tal(d.get("slut")),
        klockslag(d.get("klockslag")), d.get("zon") if isinstance(d.get("zon"), str) else None,
        str(d.get("text") or "")[:2000], str(d.get("kalla") or "app"), ursprung.get("lage"),
        emp.get("handelse_id") if isinstance(emp.get("handelse_id"), int) else None,
        d.get("start_manuell") is True, d.get("borttagen") is True,
        str(d.get("skapad") or ""), str(d.get("andrad") or ""), kontroll.get("status"),
    )


def las_export(fil: str) -> Export:
    try:
        with open(fil, encoding="utf-8-sig") as f:
            data = json.load(f)
    except json.JSONDecodeError:
        raise ValueError(f"{fil} är inte giltig JSON.") from None
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError(f"{fil} är ingen taggexport.")
    if data.get("schemaversion", 99) > SCHEMAVERSION:
        raise ValueError(f"{fil}: schemaversion {data.get('schemaversion')} stöds inte.")
    s = data.get("session") or {}
    match = s.get("match") or {}
    try:
        taggar = [_tagg(t) for t in data["taggar"]]
    except (KeyError, TypeError, AttributeError):
        raise ValueError(f"{fil}: en tagg går inte att tolka.") from None
    return Export(
        fil, str(s.get("id") or fil), "live" if s.get("lage") == "live" else "efterhand",
        "klockslag" if data.get("tidsbas") == "klockslag" else "video",
        {
            "datum": str(match.get("datum") or "")[:10],
            "motstandare": str(match.get("motstandare") or "")[:100],
            "profixio": match.get("profixio") if isinstance(match.get("profixio"), int) else None,
            "vi": "borta" if match.get("vi") == "borta" else "hemma",
        },
        "original" if (s.get("video") or {}).get("typ") == "original" else "klippt",
        (_tal((s.get("klocka") or {}).get("avvikelse_ms")) or 0.0) / 1000,
        taggar,
    )
