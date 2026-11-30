"""Filerna i VLC-paketet, YouTube-beskrivningen och taggfilen (kravspec kapitel 8).

Alla tider ut är i den klippta filen. Delarna (klipp.Del) översätter från originalets tid.
"""

import re
import xml.etree.ElementTree as ET
from bisect import bisect_right
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote

from . import klipp, utdata
from .anfall import MOTSATT, Anfall
from .sammanlas import Matchklocka, spelare_vid
from .taggar import FORMAT, MALTYPER, SCHEMAVERSION, Kodschema, Protokollrad, Tagg

KAPITELTYPER = MALTYPER + ("utvisning", "rodkort", "timeout")
VISNING = 5.0  # sekunder som en händelse står kvar i undertexten
YOUTUBE_MINSTA = 10  # sekunder mellan kapitel

Klipp = Tuple[float, float, str]  # (start, slut, rubrik)


class Match:
    """Lagnamn och översättning till klippt tid."""

    def __init__(self, delar: Sequence[klipp.Del], hemma: str, borta: str, vi: str, langd: float):
        self.delar, self.hemma, self.borta, self.langd = delar, hemma, borta, langd
        self.namn = {"vi": hemma if vi == "hemma" else borta, "mot": borta if vi == "hemma" else hemma}

    def lag_av(self, forkortning: str) -> Optional[str]:
        return next((k for k, v in self.namn.items() if v == forkortning), None)

    def klippt(self, original: Optional[float]) -> Optional[float]:
        return None if original is None else klipp.klippt_tid(self.delar, original)

    def fonster(self, fran: float, till: float) -> Optional[Tuple[float, float]]:
        """Ett utsnitt i klippt tid. None om det helt hamnar utanför klippet."""
        for d in self.delar:
            a, b = max(fran, d.start), min(till, d.start + d.langd)
            if b > a:
                return d.klippt_start + a - d.start, d.klippt_start + b - d.start
        return None


def rubrik(r: Protokollrad) -> str:
    delar = [r.handelse, r.lag]
    if r.nummer:
        delar.append(f"nr {r.nummer}")
    text = " ".join(d for d in delar if d)
    return f"{text} ({r.stallning[0]}–{r.stallning[1]})" if r.typ in MALTYPER else text


def markeringar(taggar: Sequence[Tagg]) -> List[Tagg]:
    return [t for t in taggar if t.kod == "markering" and not t.borttagen and t.start is not None]


def kapitel(m: Match, rader: Sequence[Protokollrad], taggar: Sequence[Tagg],
            med_text: bool = True) -> List[Tuple[float, str]]:
    """Halvlekar, mål, utvisningar, time-outs och markeringar. med_text: fri text i markeringar."""
    punkter = [(d.klippt_start, f"Halvlek {i}") for i, d in enumerate(m.delar, 1)]
    for r in rader:
        t = m.klippt(r.original)
        if r.typ in KAPITELTYPER and t is not None:
            punkter.append((t, rubrik(r)))
    for tagg in markeringar(taggar):
        t = m.klippt(tagg.start)
        if t is not None:
            punkter.append((t, f"Markering: {tagg.text}" if med_text and tagg.text else "Markering"))
    ihop: List[Tuple[float, str]] = []
    for t, text in sorted(punkter, key=lambda p: p[0]):
        if ihop and t - ihop[-1][0] < 0.5:
            ihop[-1] = (ihop[-1][0], f"{ihop[-1][1]} / {text}")
        else:
            ihop.append((t, text))
    return ihop


def _yttid(t: int) -> str:
    timmar, rest = divmod(t, 3600)
    minuter, sekunder = divmod(rest, 60)
    return f"{timmar}:{minuter:02d}:{sekunder:02d}" if timmar else f"{minuter:02d}:{sekunder:02d}"


def youtube(m: Match, rader: Sequence[Protokollrad], taggar: Sequence[Tagg], titel: str) -> str:
    """Beskrivning med kapitel: börjar på 00:00, minst 10 s mellan, bara tröjnummer."""
    punkter: List[Tuple[int, List[str]]] = [(0, [titel])]
    for t, text in kapitel(m, rader, taggar, med_text=False):
        sek = int(t)
        if sek - punkter[-1][0] < YOUTUBE_MINSTA or m.langd - sek < YOUTUBE_MINSTA:
            punkter[-1][1].append(text)
        else:
            punkter.append((sek, [text]))
    rader_ut = []
    for sek, texter in punkter:
        text = " / ".join(dict.fromkeys(texter)).replace("<", "").replace(">", "")
        rader_ut.append(f"{_yttid(sek) if sek else '00:00'} {text[:100]}")
    return "\n".join(rader_ut) + "\n"


def srt(m: Match, rader: Sequence[Protokollrad], taggar: Sequence[Tagg], faser: Sequence[Anfall],
        klocka: Matchklocka, avstangningar) -> str:
    """Löpande undertext: ställning, matchtid, fas och spelform."""
    mal = sorted((t, r.stallning) for r in rader
                 if r.typ in MALTYPER and (t := m.klippt(r.original)) is not None)
    handelser = sorted((t, rubrik(r)) for r in rader
                       if r.typ in KAPITELTYPER and (t := m.klippt(r.original)) is not None)
    handelser += [(t, tagg.text) for tagg in markeringar(taggar)
                  if tagg.text and (t := m.klippt(tagg.start)) is not None]
    faser = sorted((a for a in faser if a.start is not None), key=lambda a: a.start)
    starter = [a.start for a in faser]

    block: List[Tuple[int, int, str]] = []
    for sek in range(int(m.langd)):
        original = next((d.start + sek - d.klippt_start for d in reversed(m.delar)
                         if sek >= d.klippt_start), None)
        if original is None:
            continue
        halvlek = sum(sek >= d.klippt_start for d in m.delar)
        total = klocka.vid(original)
        i = bisect_right(mal, (sek, (10**6, 10**6))) - 1
        hemma, borta = mal[i][1] if i >= 0 else (0, 0)
        rad = [f"{m.hemma} {hemma}–{borta} {m.borta}   H{halvlek} {total // 60:02d}:{total % 60:02d}"]
        fas = []
        j = bisect_right(starter, original) - 1
        if faser:
            a = faser[j] if j >= 0 else None
            pagar = a is not None and (a.slut is None or original < a.slut)
            fas.append(f"Anfall {a.lag.upper()}" if pagar and a.lag else "Stopp")
        vi, mot = spelare_vid(total, avstangningar)
        fas.append(f"{vi} mot {mot}")
        rad.append(" · ".join(fas))
        rad += [text for t, text in handelser if t <= sek < t + VISNING]
        text = "\n".join(rad)
        if block and block[-1][2] == text and block[-1][1] == sek:
            block[-1] = (block[-1][0], sek + 1, text)
        else:
            block.append((sek, sek + 1, text))
    return "\n".join(
        f"{n}\n{utdata._srt_tid(a)} --> {utdata._srt_tid(b - 0.001)}\n{text}\n"
        for n, (a, b, text) in enumerate(block, 1)
    )


def spellistor(m: Match, anfall: Sequence[Anfall], rader: Sequence[Protokollrad],
               taggar: Sequence[Tagg], schema: Kodschema) -> Dict[str, List[Klipp]]:
    """Namn på spellistan -> utsnitt. Tomma listor utelämnas."""
    listor: Dict[str, List[Klipp]] = {}
    per_id = {t.id: t for t in taggar}

    def lagg(namn: str, fran: float, till: float, text: str) -> None:
        f = m.fonster(fran, till)
        if f:
            listor.setdefault(namn, []).append((f[0], f[1], text))

    def tidtext(a: Anfall) -> str:
        t = m.klippt(a.tidpunkt)
        resultat = {"miss_7m": "7-m miss", None: "utan utfall"}.get(a.resultat) or schema.namn(a.utfall)
        zon = f", {schema.zoner.get(a.zon, a.zon)}" if a.zon else ""
        return f"H{a.halvlek} {utdata.tidtext(t, 0)} {resultat}{zon}"

    for a in anfall:
        if a.lag not in MOTSATT:
            continue
        lag = a.lag.upper()
        t = a.tidpunkt if a.tidpunkt is not None else a.slut
        if t is None:
            continue
        kort = (max(t - schema.fore, a.start if a.start is not None else 0), t + schema.efter)
        tagg = per_id.get(a.utfall_tagg)
        if tagg and tagg.slut is not None and tagg.slut > tagg.start:  # satt för hand i efterhand
            kort = (tagg.start, tagg.slut)
        helt = (a.start if a.start is not None else kort[0], max(t, a.slut or t) + schema.efter)
        text = tidtext(a)
        lagg(f"Alla anfall {lag}", *helt, text)
        namn = {"mal": "mål", "raddning": "räddade skott", "utanfor": "skott utanför-stolpe-täckt",
                "tekniskt_fel": "tekniska fel", "miss_7m": "missade 7-m", None: "anfall utan utfall"}
        lagg(f"Alla {namn[a.resultat]} {lag}", *kort, text)
        if a.sjumeter:
            lagg(f"Alla 7-m {lag}", *kort, text)
        if a.zon and a.zon != "7m":
            zon = schema.zoner.get(a.zon, a.zon).replace(" / ", " och ")
            lagg(f"Alla {zon}-avslut {lag}", *kort, text)
        egna, andras = a.spelare if a.lag == "vi" else a.spelare[::-1]
        if egna != andras:
            lagg(f"{'Övertal' if egna > andras else 'Undertal'} {lag}", *helt, f"{text} ({egna} mot {andras})")

    for t in markeringar(taggar):
        till = t.slut if t.slut and t.slut > t.start else None
        lagg("Markeringar", t.start if till else t.start - schema.fore, till or t.start + schema.efter,
             t.text or "Markering")
    for r in rader:
        namn = {"utvisning": "Utvisningar", "rodkort": "Utvisningar", "timeout": "Time-outer"}.get(r.typ)
        if namn and r.original is not None:
            lagg(namn, r.original - schema.fore, r.original + schema.efter, rubrik(r))
    return {namn: sorted(klippen) for namn, klippen in sorted(listor.items())}


def filnamn(namn: str) -> str:
    return re.sub(r"[^\w \-]", "", namn).strip().replace(" ", "_") + ".xspf"


def skriv_xspf(sokvag: str, titel: str, video: str, klippen: Sequence[Klipp]) -> None:
    """Spellista för VLC. video är sökvägen till filen, relativt spellistan."""
    ns, vlc = "http://xspf.org/ns/0/", "http://www.videolan.org/vlc/playlist/ns/0/"
    program = "http://www.videolan.org/vlc/playlist/0"
    ET.register_namespace("", ns)
    ET.register_namespace("vlc", vlc)
    rot = ET.Element(f"{{{ns}}}playlist", version="1")
    ET.SubElement(rot, f"{{{ns}}}title").text = titel
    spar = ET.SubElement(rot, f"{{{ns}}}trackList")
    for nr, (start, slut, text) in enumerate(klippen):
        t = ET.SubElement(spar, f"{{{ns}}}track")
        ET.SubElement(t, f"{{{ns}}}location").text = quote(video)
        ET.SubElement(t, f"{{{ns}}}title").text = text
        ET.SubElement(t, f"{{{ns}}}duration").text = str(round((slut - start) * 1000))
        tillagg = ET.SubElement(t, f"{{{ns}}}extension", application=program)
        ET.SubElement(tillagg, f"{{{vlc}}}id").text = str(nr)
        ET.SubElement(tillagg, f"{{{vlc}}}option").text = f"start-time={start:.2f}"
        ET.SubElement(tillagg, f"{{{vlc}}}option").text = f"stop-time={slut:.2f}"
    utdata._indentera(rot)
    ET.ElementTree(rot).write(sokvag, encoding="utf-8", xml_declaration=True)


def skriv_sportscode(sokvag: str, m: Match, anfall: Sequence[Anfall], rader: Sequence[Protokollrad],
                     taggar: Sequence[Tagg], schema: Kodschema) -> int:
    """Sportscode XML: start och slut för varje tagg och en rad per kod. Ger antalet instanser."""
    instanser = []  # (start, slut, kod, färg, etiketter)

    def lagg(fran, till, kod, farg, etiketter):
        f = m.fonster(fran, till)
        if f:
            instanser.append((f[0], f[1], kod, farg, [(g, v) for g, v in etiketter if v]))

    lagfarg = {"vi": "#2f9e44", "mot": "#1c7ed6"}
    for a in anfall:
        t = a.tidpunkt if a.tidpunkt is not None else a.slut
        if t is None or a.lag not in lagfarg:
            continue
        egna, andras = a.spelare if a.lag == "vi" else a.spelare[::-1]
        resultat = "7-m miss" if a.resultat == "miss_7m" else schema.namn(a.utfall) if a.resultat else ""
        lagg(a.start if a.start is not None else t - schema.fore,
             a.slut if a.slut is not None and a.kalla == "app" else t + schema.efter,
             f"Anfall {a.lag.upper()}", lagfarg[a.lag],
             [("Utfall", resultat), ("Zon", schema.zoner.get(a.zon, "")),
              ("Spelform", f"{egna} mot {andras}"), ("Halvlek", str(a.halvlek))])
    for t in taggar:
        kod = schema.koder.get(t.kod)
        if t.borttagen or t.start is None or kod is None or kod["grupp"] == "fas":
            continue
        till = t.slut if t.slut and t.slut > t.start else None
        namn = f"{kod['namn']} {t.lag.upper()}" if t.lag else kod["namn"]
        lagg(t.start if till else t.start - schema.fore, till or t.start + schema.efter, namn,
             kod.get("farg", "#888888"), [("Zon", schema.zoner.get(t.zon, "")), ("Text", t.text)])
    for r in rader:
        lag = m.lag_av(r.lag)
        if r.typ in ("period", "ovrigt") or r.original is None:
            continue
        namn = f"Protokoll {r.handelse} {lag.upper()}" if lag else f"Protokoll {r.handelse}"
        lagg(r.original - schema.fore, r.original + schema.efter, namn, lagfarg.get(lag, "#888888"),
             [("Lag", r.lag), ("Spelare", r.nummer), ("Ställning", f"{r.stallning[0]}-{r.stallning[1]}")])

    rot = ET.Element("file")
    alla = ET.SubElement(rot, "ALL_INSTANCES")
    farger: Dict[str, str] = {}
    for nr, (start, slut, kod, farg, etiketter) in enumerate(sorted(instanser, key=lambda i: i[:3]), 1):
        farger.setdefault(kod, farg)
        instans = ET.SubElement(alla, "instance")
        for namn, varde in (("ID", nr), ("start", f"{start:.2f}"), ("end", f"{slut:.2f}"), ("code", kod)):
            ET.SubElement(instans, namn).text = str(varde)
        for grupp, text in etiketter:
            etikett = ET.SubElement(instans, "label")
            ET.SubElement(etikett, "group").text = grupp
            ET.SubElement(etikett, "text").text = text
    radnod = ET.SubElement(rot, "ROWS")
    for kod, farg in sorted(farger.items()):
        rad = ET.SubElement(radnod, "row")
        ET.SubElement(rad, "code").text = kod
        for namn, i in zip("RGB", (1, 3, 5)):
            ET.SubElement(rad, namn).text = str(int(farg[i:i + 2], 16) * 257)
    utdata._indentera(rot)
    ET.ElementTree(rot).write(sokvag, encoding="utf-8", xml_declaration=True)
    return len(instanser)


def _iso(t: Optional[float] = None) -> str:
    d = datetime.now(timezone.utc) if t is None else datetime.fromtimestamp(t, timezone.utc)
    return d.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sammanslagen(m: Match, match: dict, video: str, rader: Sequence[Protokollrad],
                 taggar: Sequence[Tagg], schema: Kodschema, rattelser: Dict[int, Tagg]) -> dict:
    """De sammanlästa taggarna i appens exportformat, med tid i den klippta filen.

    rattelser: flyttade och borttagna protokollhändelser, så att de gäller även nästa gång.
    """
    nu = _iso()
    ut = []
    for t in taggar:
        ut.append({
            "id": t.id, "kod": t.kod, "grupp": t.grupp, "lag": t.lag, "lag_manuell": t.lag_manuell,
            "start": _rund(m.klippt(t.start)), "slut": _rund(m.klippt(t.slut)),
            "start_manuell": t.start_manuell,
            "klockslag": None if t.klockslag is None else _iso(t.klockslag),
            "zon": t.zon, "text": t.text, "kalla": t.kalla,
            "ursprung": None,  # videotiderna här är slutliga och ska inte synkas om
            "skapad": t.skapad or nu, "andrad": t.andrad or None, "borttagen": t.borttagen,
        })
    for r in rader:
        if r.typ == "ovrigt" and not r.flaggad:
            continue
        ut.append({
            "id": f"emp-{r.id}", "kod": f"emp_{r.typ}", "grupp": "emp", "kalla": "emp",
            "lag": m.lag_av(r.lag), "start": _rund(m.klippt(r.original)),
            "zon": "7m" if r.typ.startswith("7m") else None,
            "emp": {
                "handelse_id": r.id, "halvlek": r.halvlek,
                "matchtid": f"{r.matchsek // 60:02d}:{r.matchsek % 60:02d}", "typ": r.typ,
                "handelse": r.handelse, "trojnummer": r.nummer,
                "stallning": f"{r.stallning[0]}-{r.stallning[1]}",
                "videotid_original": r.original, "videotid_klippt": _rund(m.klippt(r.original)),
                "justerad": r.justerad,
            },
            "kontroll": {"flaggad": True, "orsak": r.orsak or "ingen videotid", "status": "oklar"}
            if r.flaggad else None,
            "skapad": nu, "borttagen": False,
            "start_manuell": r.id in rattelser,
            "andrad": rattelser[r.id].andrad if r.id in rattelser else None,
        })
    kvar = {r.id for r in rader}
    for nr, t in rattelser.items():
        if nr not in kvar:
            ut.append({
                "id": f"emp-{nr}", "kod": t.kod, "grupp": "emp", "kalla": "emp", "lag": t.lag,
                "emp": {"handelse_id": nr}, "andrad": t.andrad, "skapad": t.skapad or nu,
                "borttagen": True,
            })
    return {
        "format": FORMAT, "schemaversion": SCHEMAVERSION,
        "kodschema": {"id": schema.id, "version": schema.version},
        "app": {"version": "verktyget"}, "exporterad": nu, "tidsbas": "video",
        "session": {
            "id": f"verktyg-{match.get('profixio') or match.get('datum') or 'match'}",
            "lage": "efterhand", "skapad": nu, "andrad": nu, "match": match,
            "video": {"filnamn": video, "langd_s": round(m.langd, 3), "typ": "klippt"},
        },
        "taggar": ut,
        "logg": [],
    }


def _rund(t: Optional[float]) -> Optional[float]:
    return None if t is None else round(t, 3)
