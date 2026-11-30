"""Gör om fas- och utfallstaggar till anfall.

Samma regler som app/js/modell.js; båda provas mot tests/fall/anfall.json.
"""

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from .taggar import Kodschema, Tagg

MOTSATT = {"vi": "mot", "mot": "vi"}


@dataclass
class Anfall:
    lag: Optional[str]
    start: Optional[float]
    slut: Optional[float] = None
    utfall: Optional[str] = None  # kod ur schemat
    resultat: Optional[str] = None  # mal, raddning, utanfor, tekniskt_fel, miss_7m
    zon: Optional[str] = None
    sjumeter: bool = False
    auto: bool = False
    start_tagg: Optional[str] = None
    utfall_tagg: Optional[str] = None
    avslut: str = "pagar"  # utfall, fasbyte, stopp eller pagar
    # Fylls i av sammanläsningen.
    kalla: str = "app"  # app eller protokoll
    paus: float = 0.0
    halvlek: int = 1
    tidpunkt: Optional[float] = None  # avslutets tid, protokollets om målet finns där
    handelse_id: Optional[int] = None
    spelare: Tuple[int, int] = (6, 6)  # utespelare (VI, MOT)
    anmarkningar: List[str] = field(default_factory=list)

    @property
    def langd(self) -> Optional[float]:
        if self.start is None or self.slut is None or self.kalla != "app":
            return None
        return max(self.slut - self.start - self.paus, 0.0)


def harled(taggar: Sequence[Tagg], schema: Kodschema) -> List[Anfall]:
    """Anfall ur taggar med videotid i start. Protokollrader och borttagna taggar hoppas över."""
    lista: List[Anfall] = []
    nu: Optional[Anfall] = None

    def stang(a: Anfall, slut: float, avslut: str) -> None:
        # Ett automatiskt påbörjat anfall som avbryts direkt har aldrig ägt rum.
        if (a.auto and not a.sjumeter and avslut != "utfall"
                and slut - a.start < schema.kortaste_autoanfall):
            return
        a.slut, a.avslut = slut, avslut
        lista.append(a)

    i_ordning = sorted(
        (t for t in taggar if not t.borttagen and t.start is not None and t.kalla != "emp"),
        key=lambda t: (t.start, t.skapad),
    )
    for t in i_ordning:
        kod = schema.koder.get(t.kod)
        if kod is None:
            continue
        if kod["grupp"] == "fas":
            lag = t.lag if t.lag_manuell else kod.get("lag")
            if lag is None:
                if nu:
                    stang(nu, t.start, "stopp")
                nu = None
            elif nu is None:
                nu = Anfall(lag, t.start, start_tagg=t.id)
            elif nu.lag != lag:
                stang(nu, t.start, "fasbyte")
                nu = Anfall(lag, t.start, start_tagg=t.id)
            else:  # taggaren bekräftar det pågående anfallet
                nu.auto = False
                nu.start_tagg = nu.start_tagg or t.id
        elif kod["grupp"] == "utfall":
            if t.lag_manuell:
                lag = t.lag
            else:
                lag = nu.lag if nu and nu.lag else t.lag
            if nu and lag and nu.lag and lag != nu.lag:
                stang(nu, t.start, "fasbyte")
                nu = None
            if nu and nu.lag is None:
                nu.lag = lag
            lag = lag or (nu.lag if nu else None)
            if not kod.get("byter_fas"):  # tilldömd 7-m: anfallet fortsätter
                nu = nu or Anfall(lag, None)
                nu.sjumeter = True
                continue
            a = nu or Anfall(lag, None)
            a.utfall, a.resultat, a.zon, a.utfall_tagg = kod["id"], kod["resultat"], t.zon, t.id
            stang(a, t.start, "utfall")
            motstandare = MOTSATT.get(a.lag)
            nu = Anfall(motstandare, t.start, auto=True) if motstandare else None
    if nu:
        lista.append(nu)
    return lista
