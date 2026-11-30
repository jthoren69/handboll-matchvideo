"""Kapitel, undertexter, arbetsprotokoll och taggfil."""

import csv
import xml.etree.ElementTree as ET
from typing import List, Optional, Sequence, Tuple

from .klipp import Del, klippt_tid
from .synk import Synkad

KAPITELTYPER = ("mal", "7m", "7m_miss", "utvisning", "rodkort", "timeout")
TAGG_FORE, TAGG_EFTER = 15.0, 5.0
UNDERTEXT_SEKUNDER = 5.0

ETIKETTER = {
    "mal": "Mål", "7m": "Tilldömd 7-m", "7m_miss": "7-m miss", "utvisning": "Utvisning",
    "rodkort": "Rött kort", "varning": "Varning", "timeout": "Time-out",
}

Lag = Tuple[str, str]  # (hemmalag, bortalag)


def tidtext(sekunder: Optional[float], decimaler: int = 1) -> str:
    if sekunder is None:
        return ""
    enheter = round(sekunder * 10**decimaler)
    hela, rest = divmod(enheter, 10**decimaler)
    timmar, hela = divmod(hela, 3600)
    minuter, sek = divmod(hela, 60)
    svans = f".{rest:0{decimaler}d}" if decimaler else ""
    return f"{timmar}:{minuter:02d}:{sek:02d}{svans}"


def matchtid(s: Synkad, halvlekslangd: int) -> str:
    total = s.handelse.sekund + (s.handelse.halvlek - 1) * halvlekslangd
    return f"{total // 60:02d}:{total % 60:02d}"


def lagnamn(s: Synkad, lag: Lag) -> str:
    return {"hemma": lag[0], "borta": lag[1]}.get(s.handelse.sida, "")


def etikett(s: Synkad) -> str:
    h = s.handelse
    if h.typ == "mal" and h.sjumetersmal:
        return "7-m mål"
    return ETIKETTER.get(h.typ, h.text)


def stallning(s: Synkad, lag: Lag) -> str:
    return f"{lag[0]} {s.handelse.hemma}–{s.handelse.borta} {lag[1]}"


def _rubrik(s: Synkad, lag: Lag) -> str:
    delar = [etikett(s), lagnamn(s, lag)]
    if s.handelse.nummer:
        delar.append(f"nr {s.handelse.nummer}")
    return " ".join(d for d in delar if d)


def _i_klippet(synkade: Sequence[Synkad], delar: Sequence[Del]) -> List[Tuple[float, Synkad]]:
    ut = []
    for s in synkade:
        if s.handelse.typ in KAPITELTYPER and s.videotid is not None:
            t = klippt_tid(delar, s.videotid)
            if t is not None:
                ut.append((t, s))
    return sorted(ut, key=lambda p: p[0])


def _esc_metadata(text: str) -> str:
    for tecken in ("\\", "=", ";", "#", "\n"):
        text = text.replace(tecken, "\\" + tecken)
    return text


def kapitellista(
    synkade: Sequence[Synkad],
    delar: Sequence[Del],
    halvleksstarter: Sequence[Tuple[int, float]],
    lag: Lag,
) -> List[Tuple[float, str]]:
    """(tid i klippt fil, rubrik). halvleksstarter är (nummer, videotid i original)."""
    punkter: List[Tuple[float, str]] = []
    for nummer, original in halvleksstarter:
        # Halvlekens kapitel börjar där dess del börjar, så att marginalen följer med.
        d = next((d for d in delar if d.start <= original <= d.slut), None)
        if d is not None:
            borjar_del = not any(d.start <= t < original for _, t in halvleksstarter)
            punkter.append(
                (d.klippt_start if borjar_del else klippt_tid(delar, original), f"Halvlek {nummer}")
            )
    for t, s in _i_klippet(synkade, delar):
        punkter.append((t, f"{_rubrik(s, lag)} ({s.handelse.hemma}–{s.handelse.borta})"))
    punkter.sort(key=lambda p: p[0])

    # Kapitel som hamnar inom en halv sekund slås ihop.
    ihop: List[Tuple[float, str]] = []
    for t, rubrik in punkter:
        if ihop and t - ihop[-1][0] < 0.5:
            ihop[-1] = (ihop[-1][0], f"{ihop[-1][1]} / {rubrik}")
        else:
            ihop.append((t, rubrik))
    return ihop


def kapitelmetadata(kapitel: Sequence[Tuple[float, str]], langd: float) -> str:
    rader = [";FFMETADATA1"]
    for i, (t, rubrik) in enumerate(kapitel):
        slut = kapitel[i + 1][0] if i + 1 < len(kapitel) else langd
        rader += [
            "[CHAPTER]", "TIMEBASE=1/1000",
            f"START={round(t * 1000)}", f"END={round(slut * 1000)}",
            f"title={_esc_metadata(rubrik)}",
        ]
    return "\n".join(rader) + "\n"


def _srt_tid(t: float) -> str:
    ms = round(t * 1000)
    timmar, ms = divmod(ms, 3_600_000)
    minuter, ms = divmod(ms, 60_000)
    sekunder, ms = divmod(ms, 1000)
    return f"{timmar:02d}:{minuter:02d}:{sekunder:02d},{ms:03d}"


def srt(synkade: Sequence[Synkad], delar: Sequence[Del], lag: Lag) -> str:
    # Händelser inom en sekund visas i samma textblock.
    block: List[Tuple[float, List[Synkad]]] = []
    for t, s in _i_klippet(synkade, delar):
        if block and t - block[-1][0] < 1.0:
            block[-1][1].append(s)
        else:
            block.append((t, [s]))
    ut = []
    for i, (t, grupp) in enumerate(block):
        slut = t + UNDERTEXT_SEKUNDER
        if i + 1 < len(block):
            slut = min(slut, block[i + 1][0] - 0.001)
        rader = [_rubrik(s, lag) for s in grupp] + [stallning(grupp[-1], lag)]
        ut.append(f"{i + 1}\n{_srt_tid(t)} --> {_srt_tid(slut)}\n" + "\n".join(rader) + "\n")
    return "\n".join(ut)


def _saker_cell(text: str) -> str:
    """Hindrar att kalkylprogram tolkar fri text som formel."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def skriv_csv(
    sokvag: str,
    synkade: Sequence[Synkad],
    delar: Sequence[Del],
    lag: Lag,
    halvlekslangd: int,
    med_namn: bool = False,
) -> None:
    kolumner = [
        "handelse_id", "halvlek", "matchtid", "klockslag", "lag", "handelse", "trojnummer",
        "stallning", "videotid_original", "videotid_klippt", "justerad", "kommentar",
    ]
    if med_namn:
        kolumner.append("namn")
    # Semikolon och BOM: öppnas rätt i kalkylprogram med svenska inställningar.
    with open(sokvag, "w", encoding="utf-8-sig", newline="") as fil:
        skrivare = csv.writer(fil, delimiter=";")
        skrivare.writerow(kolumner)
        for s in synkade:
            h = s.handelse
            klippt = None if s.videotid is None else klippt_tid(delar, s.videotid)
            kommentar = "; ".join(k for k in (s.kommentar, h.kommentar) if k)
            rad = [
                h.id, h.halvlek, matchtid(s, halvlekslangd), h.klockslag, lagnamn(s, lag),
                etikett(s), h.nummer, f"{h.hemma}-{h.borta}", tidtext(s.videotid),
                tidtext(klippt), "ja" if s.justerad else "nej", _saker_cell(kommentar),
            ]
            if med_namn:
                rad.append(_saker_cell(h.spelare))
            skrivare.writerow(rad)


def skriv_xml(
    sokvag: str, synkade: Sequence[Synkad], delar: Sequence[Del], lag: Lag, langd: float
) -> None:
    """Taggfil i Sportscodes XML-format, som även LongoMatch läser in."""
    rot = ET.Element("file")
    alla = ET.SubElement(rot, "ALL_INSTANCES")
    koder: List[Tuple[str, Optional[str]]] = []
    for nummer, (t, s) in enumerate(_i_klippet(synkade, delar), 1):
        h = s.handelse
        kod = " ".join(d for d in (etikett(s), lagnamn(s, lag)) if d)
        if (kod, h.sida) not in koder:
            koder.append((kod, h.sida))
        instans = ET.SubElement(alla, "instance")
        ET.SubElement(instans, "ID").text = str(nummer)
        ET.SubElement(instans, "start").text = f"{max(t - TAGG_FORE, 0):.2f}"
        ET.SubElement(instans, "end").text = f"{min(t + TAGG_EFTER, langd):.2f}"
        ET.SubElement(instans, "code").text = kod
        for grupp, text in (
            ("Halvlek", str(h.halvlek)),
            ("Lag", lagnamn(s, lag)),
            ("Spelare", h.nummer),
            ("Ställning", f"{h.hemma}-{h.borta}"),
        ):
            if text:
                etikettnod = ET.SubElement(instans, "label")
                ET.SubElement(etikettnod, "group").text = grupp
                ET.SubElement(etikettnod, "text").text = text
    rader = ET.SubElement(rot, "ROWS")
    farger = {"hemma": ("0", "35000", "0"), "borta": ("0", "0", "50000")}
    for kod, sida in sorted(koder, key=lambda k: k[0]):
        rad = ET.SubElement(rader, "row")
        ET.SubElement(rad, "code").text = kod
        for namn, varde in zip("RGB", farger.get(sida, ("30000", "30000", "30000"))):
            ET.SubElement(rad, namn).text = varde
    _indentera(rot)
    ET.ElementTree(rot).write(sokvag, encoding="utf-8", xml_declaration=True)


def _indentera(nod: ET.Element, niva: int = 0) -> None:
    if len(nod):
        nod.text = "\n" + "  " * (niva + 1)
        for barn in nod:
            _indentera(barn, niva + 1)
            barn.tail = "\n" + "  " * (niva + 1)
        nod[-1].tail = "\n" + "  " * niva
