"""Sammanläsning av protokoll, video och appens taggar (kravspec kapitel 7).

All tid räknas här i originalfilens videotid. Originalinspelningen är obruten, så en
livetaggs klockslag och videotiden skiljer sig med en fast förskjutning.
"""

from bisect import bisect_right
from dataclasses import dataclass, field, replace
from statistics import median
from typing import Dict, List, Optional, Sequence, Tuple

from . import klipp
from .anfall import Anfall, harled
from .taggar import MALTYPER, Export, Kodschema, Protokollrad, Tagg

TOLERANS_SYNK = 5.0  # s, appmål mot protokollmål (acceptanskriterium 3)
MINSTA_ANDEL = 0.5  # så stor del av appens mål måste stämma för att synken ska godtas
KOPPLING = 10.0  # s, appens zon kopplas till protokollets mål inom detta
KROCK = 8.0  # s, livetagg och efterhandstagg i samma grupp räknas som samma sak
UTVISNING = 120  # s matchtid


# ---------- den klippta filens delar ----------

def delar_ur_protokoll(
    rader: Sequence[Protokollrad], klippt_langd: Optional[float] = None,
    start_halvlek_2: Optional[float] = None,
) -> List[klipp.Del]:
    """Delarna i den klippta filen, härledda ur protokollets tidspar (en del per halvlek)."""
    par: Dict[int, List[Protokollrad]] = {}
    for r in rader:
        if r.original is not None and r.klippt is not None:
            par.setdefault(r.halvlek, []).append(r)
    if not par:
        raise ValueError("Protokollet saknar videotider i både original och klippt fil.")
    skillnad = {h: median(r.original - r.klippt for r in x) for h, x in par.items()}
    halvlekar = sorted(par)
    granser = [0.0]
    for forra, nasta in zip(halvlekar, halvlekar[1:]):
        if abs(skillnad[nasta] - skillnad[forra]) < 1:  # samma del (marginalerna överlappade)
            granser.append((max(r.klippt for r in par[forra]) + min(r.klippt for r in par[nasta])) / 2)
        elif nasta == 2 and start_halvlek_2 is not None:
            granser.append(start_halvlek_2)
        else:
            granser.append((max(r.klippt for r in par[forra]) + min(r.klippt for r in par[nasta])) / 2)
    slut = klippt_langd or max(r.klippt for x in par.values() for r in x) + 60
    delar = []
    for i, h in enumerate(halvlekar):
        till = granser[i + 1] if i + 1 < len(granser) else slut
        delar.append(klipp.Del(granser[i] + skillnad[h], till + skillnad[h], granser[i], till - granser[i]))
    return delar


def original_tid(delar: Sequence[klipp.Del], klippt: float) -> float:
    i = max(bisect_right([d.klippt_start for d in delar], klippt) - 1, 0)
    return delar[i].start + (klippt - delar[i].klippt_start)


def halvlek_vid(delar: Sequence[klipp.Del], original: float) -> int:
    return 2 if len(delar) > 1 and original >= delar[1].start - 30 else 1


# ---------- synk ----------

Punkt = Tuple[float, Optional[str]]  # (tid, lag)


def _para(app: Sequence[Punkt], emp: Sequence[Punkt], c: float, tolerans: float):
    """(appindex, protokollindex, avvikelse), närmaste först, var och en används en gång."""
    kandidater = sorted(
        ((abs(a[0] - c - e[0]), i, j, a[0] - c - e[0])
         for i, a in enumerate(app) for j, e in enumerate(emp)
         if (not a[1] or not e[1] or a[1] == e[1]) and abs(a[0] - c - e[0]) <= tolerans),
    )
    tagna_a, tagna_e, ut = set(), set(), []
    for _, i, j, avvikelse in kandidater:
        if i not in tagna_a and j not in tagna_e:
            tagna_a.add(i)
            tagna_e.add(j)
            ut.append((i, j, avvikelse))
    return ut


def uppskatta_forskjutning(
    app: Sequence[Punkt], emp: Sequence[Punkt], tolerans: float = TOLERANS_SYNK, minst: int = 3
) -> Optional[float]:
    """Förskjutningen (app − protokoll) där flest mål för samma lag stämmer, som median."""
    basta = None
    for a in app:
        for e in emp:
            if a[1] and e[1] and a[1] != e[1]:
                continue
            par = _para(app, emp, a[0] - e[0], tolerans)
            poang = (len(par), -sum(abs(p[2]) for p in par))
            if basta is None or poang > basta[0]:
                basta = (poang, par)
    if basta is None or basta[0][0] < minst:
        return None
    return median(app[i][0] - emp[j][0] for i, j, _ in basta[1])


@dataclass
class Synk:
    """Hur en livefil lagts på videotiden."""

    fil: str
    forskjutning: Dict[int, float]  # per halvlek: klockslag − videotid
    appmal: int
    inom_tolerans: int
    avvikelser: List[str] = field(default_factory=list)
    mot_protokollets_klocka: Optional[float] = None  # app → protokoll (kapitel 7.1), sekunder


def synka_live(export: Export, rader: Sequence[Protokollrad], lag_av, schema: Kodschema,
               delar: Sequence[klipp.Del]) -> Tuple[List[Tagg], Synk]:
    """Ger livetaggarna videotid i originalfilen. lag_av översätter protokollets lag till vi/mot."""
    tider = {t.id: t.klockslag + export.klockavvikelse for t in export.taggar if t.klockslag is not None}
    appmal = [t for t in export.taggar
              if not t.borttagen and t.id in tider
              and schema.koder.get(t.kod, {}).get("resultat") == "mal"]
    app = [(tider[t.id], t.lag) for t in appmal]
    mal = [r for r in rader if r.typ in MALTYPER and r.original is not None]

    mot_klocka = None
    med_klocka = [r for r in mal if r.klockslag is not None]
    if len(med_klocka) >= 3:
        # Kapitel 7.1: appen mot protokollets klocka, därefter protokollets klocka mot videon.
        d = uppskatta_forskjutning(app, [(r.klockslag, lag_av(r.lag)) for r in med_klocka], 10.0)
        if d is not None:
            mot_klocka = -d

    c: Dict[int, float] = {}
    alla = uppskatta_forskjutning(app, [(r.original, lag_av(r.lag)) for r in mal])
    for h in (1, 2):
        per = uppskatta_forskjutning(app, [(r.original, lag_av(r.lag)) for r in mal if r.halvlek == h])
        if per is not None:
            c[h] = per
        elif alla is not None:
            c[h] = alla
    if not c:
        raise ValueError(
            f"{export.fil}: kan inte synkas, minst tre mål måste stämma med protokollet. "
            "Läs in filen i efterhandsläget, synka för hand och exportera därifrån."
        )
    c.setdefault(1, c.get(2))
    c.setdefault(2, c.get(1))

    def video(t: float) -> float:
        # Halvlekens förskjutning väljs efter var taggen hamnar i videon.
        h = halvlek_vid(delar, t - c[1])
        return t - c[h]

    ut = [replace(t, start=video(tider[t.id]) if t.id in tider else None, slut=None) for t in export.taggar]
    video_app = [(video(tider[t.id]), t.lag) for t in appmal]
    video_emp = [(r.original, lag_av(r.lag)) for r in mal]
    par = _para(video_app, video_emp, 0.0, TOLERANS_SYNK)
    synk = Synk(export.fil, c, len(appmal), len(par), mot_protokollets_klocka=mot_klocka)
    if len(par) < MINSTA_ANDEL * len(appmal):
        raise ValueError(
            f"{export.fil}: bara {len(par)} av {len(appmal)} appmål stämmer med protokollet, "
            "så synken går inte att lita på. Gäller filen den här matchen och är VI rätt valt? "
            "Annars: synka för hand i efterhandsläget och exportera därifrån."
        )
    parade = {i for i, _, _ in par}
    for i, (t, lag) in enumerate(video_app):
        if i not in parade:
            narmast = min((abs(t - e[0]) for e in video_emp if not lag or e[1] == lag), default=None)
            synk.avvikelser.append(
                f"appmål vid {t:.0f} s har inget protokollmål inom {TOLERANS_SYNK:.0f} s"
                + (f" (närmast {narmast:.0f} s bort)" if narmast is not None else "")
            )
    return ut, synk


# ---------- sammanslagning av exportfiler ----------

@dataclass
class Sammanslagning:
    taggar: List[Tagg]  # appens taggar, även borttagna; start i originalfilens tid
    rader: List[Protokollrad]  # protokollet efter rättelser
    synk: List[Synk]
    borttagna_handelser: List[int]
    rattade_handelser: List[int]
    ersatta_livetaggar: int = 0
    utan_tid: int = 0
    rattelser: Dict[int, Tagg] = field(default_factory=dict)  # flyttade och borttagna händelser


def sla_ihop(
    exporter: Sequence[Export], rader: Sequence[Protokollrad], delar: Sequence[klipp.Del],
    lag_av, schema: Kodschema,
) -> Sammanslagning:
    """Slår ihop filerna per tagg-id. Efterhandstaggar går före livetaggar (kapitel 7.0)."""
    synkar: List[Synk] = []
    valda: Dict[str, Tuple[Tuple[int, str], Tagg]] = {}
    rattelser: Dict[int, Tagg] = {}
    utan_tid = 0

    for export in sorted(exporter, key=lambda e: e.lage != "live"):
        if export.tidsbas == "klockslag":
            taggar, synk = synka_live(export, rader, lag_av, schema, delar)
            synkar.append(synk)
        else:
            omrakna = (lambda t: None if t is None else original_tid(delar, t)) \
                if export.videotyp == "klippt" else (lambda t: t)
            taggar = [replace(t, start=omrakna(t.start), slut=omrakna(t.slut)) for t in export.taggar]
        rang = 1 if export.lage == "efterhand" else 0
        for t in taggar:
            if t.kalla == "emp":
                if t.handelse_id is not None and (t.andrad or t.borttagen):
                    forra = rattelser.get(t.handelse_id)
                    if forra is None or t.andrad >= forra.andrad:
                        rattelser[t.handelse_id] = t
                continue
            nyckel = (rang, t.andrad or t.skapad)
            forra = valda.get(t.id)
            if forra is None:
                valda[t.id] = (nyckel, t)
            elif nyckel >= forra[0]:
                # En osynkad kopia i efterhandsläget behåller tiden från synken.
                if t.start is None:
                    t = replace(t, start=forra[1].start)
                valda[t.id] = (nyckel, t)

    # Krock mellan oberoende taggning: efterhandstaggen ersätter en livetagg i närheten.
    egna = [t for (rang, _), t in valda.values()
            if rang == 1 and t.ursprung_lage != "live" and not t.borttagen and t.start is not None]
    ersatta = 0
    taggar = []
    for (rang, _), t in valda.values():
        if (rang == 0 and not t.borttagen and t.start is not None and t.grupp in ("fas", "utfall")
                and any(e.grupp == t.grupp and abs(e.start - t.start) <= KROCK for e in egna)):
            t = replace(t, borttagen=True)
            ersatta += 1
        if t.start is None and not t.borttagen:
            utan_tid += 1
        taggar.append(t)

    nya_rader, borttagna, rattade = [], [], []
    for r in rader:
        t = rattelser.get(r.id)
        if t is None:
            nya_rader.append(r)
            continue
        if t.borttagen:
            borttagna.append(r.id)
            continue
        # Bara en flyttad händelse ändrar tiden. t.start är redan omräknad till originaltid.
        if t.start_manuell and t.start is not None:
            r = replace(r, original=t.start, klippt=klipp.klippt_tid(delar, t.start),
                        flaggad=False, justerad=True)
            rattade.append(r.id)
        elif t.status in ("kontrollerad", "rattad"):
            r = replace(r, flaggad=False)
        nya_rader.append(r)

    taggar.sort(key=lambda t: (t.start is None, t.start or 0, t.skapad))
    gjorda = {i: rattelser[i] for i in borttagna + rattade}
    return Sammanslagning(taggar, nya_rader, synkar, borttagna, rattade, ersatta, utan_tid, gjorda)


# ---------- matchklocka och spelform ----------

class Matchklocka:
    """Total matchtid (sekunder) vid en videotid, helst ur avläsningen av resultattavlan."""

    def __init__(self, rader: Sequence[Protokollrad], delar: Sequence[klipp.Del],
                 halvlekslangd: int, avlasningar: Sequence[dict] = ()):
        self.delar, self.langd = delar, halvlekslangd
        self.tavla = sorted((a["t"], a["klocka"]) for a in avlasningar if a.get("klocka") is not None)
        # Utan tavla: räta linjer mellan protokollets händelser, per halvlek.
        self.punkter = {
            h: sorted((r.original, r.matchsek) for r in rader
                      if r.halvlek == h and r.original is not None and r.typ != "period")
            for h in (1, 2)
        }

    def vid(self, t: float) -> int:
        h = halvlek_vid(self.delar, t)
        bas, tak = (h - 1) * self.langd, h * self.langd
        i = bisect_right(self.tavla, (t, 10**9)) - 1
        if i >= 0 and t - self.tavla[i][0] <= 20:
            klocka = self.tavla[i][1]
            if h == 2 and klocka < self.langd - 90:  # klockan börjar om i andra halvlek
                klocka += self.langd
            if bas <= klocka <= tak + 90:
                return min(klocka, tak)
        punkter = self.punkter.get(h) or []
        if not punkter:
            start = self.delar[min(h, len(self.delar)) - 1].start
            return int(min(max(bas + t - start, bas), tak))
        i = bisect_right(punkter, (t, 10**9))
        if i == 0:
            return int(max(punkter[0][1] - (punkter[0][0] - t), bas))
        if i == len(punkter):
            return int(min(punkter[-1][1] + (t - punkter[-1][0]), tak))
        (t0, m0), (t1, m1) = punkter[i - 1], punkter[i]
        return int(m0 + (m1 - m0) * ((t - t0) / (t1 - t0) if t1 > t0 else 0))


def utvisningar(rader: Sequence[Protokollrad], lag_av) -> List[Tuple[int, str]]:
    """(matchtid, lag). Ett rött kort som kommer med en utvisning räknas en gång."""
    ut = {}
    for r in rader:
        lag = lag_av(r.lag)
        if r.typ in ("utvisning", "rodkort") and lag:
            ut[(r.matchsek, lag, r.nummer)] = (r.matchsek, lag)
    return sorted(ut.values())


def spelare_vid(matchsek: float, avstangningar: Sequence[Tuple[int, str]]) -> Tuple[int, int]:
    antal = {"vi": 6, "mot": 6}
    for start, lag in avstangningar:
        if start <= matchsek < start + UTVISNING:
            antal[lag] = max(antal[lag] - 1, 3)
    return antal["vi"], antal["mot"]


# ---------- anfallen enligt reglerna ----------

def bygg_anfall(s: Sammanslagning, delar: Sequence[klipp.Del], klocka: Matchklocka, lag_av,
                schema: Kodschema) -> Tuple[List[Anfall], List[str]]:
    """Anfallen med protokollet som huvudkälla för mål och 7-m (kapitel 7.3)."""
    taggar = list(s.taggar)
    if len(delar) > 1:  # inget anfall fortsätter över halvtid
        taggar.append(Tagg("halvtid", "stopp", "fas", start=delar[1].start, skapad="~"))
    anfall = harled(taggar, schema)
    anmarkningar: List[str] = []

    # Ett anfall som bröts av ett stopp och återupptas av samma lag är ett och samma.
    ihop: List[Anfall] = []
    for a in anfall:
        forra = ihop[-1] if ihop else None
        if (forra and forra.avslut == "stopp" and not forra.sjumeter and forra.lag == a.lag
                and a.start is not None and forra.start is not None
                and halvlek_vid(delar, forra.start) == halvlek_vid(delar, a.start)):
            a.paus = forra.paus + (a.start - forra.slut)
            a.start, a.start_tagg = forra.start, forra.start_tagg
            ihop[-1] = a
        else:
            ihop.append(a)
    anfall = ihop

    for a in anfall:
        a.tidpunkt = a.slut

    def omfattar(a: Anfall, t: float) -> bool:
        fran = a.start if a.start is not None else (a.slut or t) - KOPPLING
        till = a.slut if a.slut is not None else t
        # Ett automatiskt påbörjat anfall börjar med förra avslutet och kan inte innehålla det
        # eller något som hände strax därefter. En fasknapp kan ha tryckts något sent.
        marginal = -3 if a.auto else 3
        return fran - marginal <= t <= till + KOPPLING

    mal = [r for r in s.rader if r.typ in MALTYPER and r.original is not None and lag_av(r.lag)]
    appmal = [a for a in anfall if a.resultat == "mal"]
    par = _para([(a.slut, a.lag) for a in appmal], [(r.original, lag_av(r.lag)) for r in mal], 0.0, KOPPLING)
    kopplade = {j: appmal[i] for i, j, _ in par}
    bekraftade = {id(a) for a in kopplade.values()}

    for a in appmal:
        if id(a) not in bekraftade:
            a.resultat = None
            a.anmarkningar.append("mål i appen saknas i protokollet")

    extra: List[Anfall] = []
    for j, r in enumerate(mal):
        lag = lag_av(r.lag)
        a = kopplade.get(j)
        if a is None:
            # Ett anfall utan utfall (t.ex. efter 7-m) får utfallet ur protokollet.
            a = next((x for x in anfall if x.lag == lag and x.resultat is None and omfattar(x, r.original)), None)
        if a is None:
            a = Anfall(lag, None, r.original, kalla="protokoll", avslut="utfall")
            a.anmarkningar.append("mål utan taggat anfall")
            extra.append(a)
        a.resultat, a.utfall, a.tidpunkt, a.handelse_id = "mal", "mal", r.original, r.id
        a.anmarkningar = [x for x in a.anmarkningar if not x.startswith("mål i appen")]
        if r.typ == "7m_mal":
            a.zon, a.sjumeter = "7m", True

    for r in s.rader:
        lag = lag_av(r.lag)
        if r.typ not in ("7m", "7m_miss") or r.original is None or not lag:
            continue
        a = next((x for x in anfall if x.lag == lag and omfattar(x, r.original)
                  and (x.resultat != "mal")), None)
        if r.typ == "7m":
            if a:
                a.sjumeter = True
            continue
        if a is None:
            a = Anfall(lag, None, r.original, kalla="protokoll", avslut="utfall", sjumeter=True)
            extra.append(a)
        a.sjumeter, a.zon, a.handelse_id = True, "7m", r.id
        if a.resultat is None:
            a.resultat, a.tidpunkt = "miss_7m", r.original

    anfall = sorted(anfall + extra, key=lambda a: a.tidpunkt if a.tidpunkt is not None else a.start or 0)
    # Anfall som bröts av ett stopp utan utfall och inte återupptogs räknas inte.
    anfall = [a for a in anfall if not (a.avslut in ("stopp", "pagar") and a.resultat is None and not a.sjumeter)]

    avstangningar = utvisningar(s.rader, lag_av)
    for a in anfall:
        if a.resultat is None:
            a.anmarkningar.append("anfall utan utfall")
        slut = a.tidpunkt if a.tidpunkt is not None else a.slut
        start = a.start if a.start is not None else slut - schema.fore
        a.halvlek = halvlek_vid(delar, slut)
        a.spelare = spelare_vid(klocka.vid((start + slut) / 2), avstangningar)
        if a.lag is None:
            anmarkningar.append(f"anfall utan lag vid {slut:.0f} s")
    return anfall, anmarkningar
