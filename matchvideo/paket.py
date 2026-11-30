"""Slår ihop appens taggar med protokollet och videon och skapar VLC-paket och rapport.

    python3 -m matchvideo.paket STAM [TAGGFIL.json ...]

STAM är sökvägen till matchens filer utan ändelse, så att STAM_protokoll.csv och
STAM_klippt.mp4 finns (skapade av python3 -m matchvideo). Allt skrivs i STAM_paket/.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from typing import List, Optional, Sequence

from . import klipp, nyckeltal, paketfiler, utdata
from .anfall import harled
from .sammanlas import (TOLERANS_SYNK, Matchklocka, bygg_anfall, delar_ur_protokoll, sla_ihop,
                        utvisningar)
from .taggar import Tagg, hemmalag, las_export, las_protokoll, las_schema

STANDARD_HALVLEK = 30 * 60


def argument(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python3 -m matchvideo.paket", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("stam", help="matchens filer utan ändelse (eller protokollfilen)")
    p.add_argument("taggar", nargs="*", help="exportfiler från appen (live och efterhand)")
    p.add_argument("--utkatalog", help="standard: STAM_paket")
    p.add_argument("--vi", choices=("hemma", "borta"), help="standard: ur exportfilen")
    p.add_argument("--lag", help="lagförkortningar HEMMA,BORTA om de inte kan härledas")
    p.add_argument("--utan-video", action="store_true", help="skriv ingen ny videofil")
    return p.parse_args(argv)


def _json(fil: str) -> dict:
    if not os.path.isfile(fil):
        return {}
    with open(fil, encoding="utf-8") as f:
        return json.load(f)


def _kapitelstart(video: str, titel: str) -> Optional[float]:
    ut = klipp._kor(["ffprobe", "-v", "error", "-show_chapters", "-of", "json", video])
    for k in json.loads(ut).get("chapters", []):
        if k.get("tags", {}).get("title", "").startswith(titel):
            return float(k["start_time"])
    return None


def skriv_video(klippt: str, kapitel, langd: float, utfil: str, mapp: str) -> None:
    """Ny kopia av den klippta filen med nya kapitel, utan omkodning."""
    metadata = os.path.join(mapp, "kapitel.txt")
    with open(metadata, "w", encoding="utf-8") as f:
        f.write(utdata.kapitelmetadata(kapitel, langd))
    tillfallig = os.path.join(mapp, "paket.mp4")
    klipp._kor(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", klippt, "-i", metadata,
                "-map", "0:v:0", "-map", "0:a?", "-map_metadata", "1", "-map_chapters", "1",
                "-c", "copy", "-movflags", "+faststart", tillfallig])
    os.replace(tillfallig, utfil)


def _kvalitet(s, anfall, match, rader) -> List[tuple]:
    appanfall = [a for a in anfall if a.kalla == "app"]
    med = sum(a.resultat is not None for a in appanfall)
    block = [("h", 2, "Datakvalitet"), ("l", [
        f"Taggade anfall med utfall: {nyckeltal.andel(med, len(appanfall))} (mål: minst 90 %)",
        f"Mål i protokollet utan taggat anfall: {sum(a.kalla == 'protokoll' for a in anfall if a.resultat == 'mal') if appanfall else '–'}",
        f"Livetaggar ersatta av efterhandstaggar: {s.ersatta_livetaggar}",
        f"Taggar utan videotid (inte med): {s.utan_tid}",
        f"Protokollrader rättade: {len(s.rattade_handelser)}, borttagna: {len(s.borttagna_handelser)}, "
        f"fortfarande flaggade: {sum(r.flaggad for r in rader)}",
    ])]
    for synk in s.synk:
        punkter = [
            f"Appmål inom ±{TOLERANS_SYNK:.0f} s från protokollets mål: {synk.inom_tolerans} av {synk.appmal}",
            "Förskjutning klockslag − videotid: skillnad mellan halvlekarna "
            f"{synk.forskjutning[2] - synk.forskjutning[1]:+.1f} s",
        ]
        if synk.mot_protokollets_klocka is not None:
            punkter.append(f"Protokollets klocka − appens klocka: {synk.mot_protokollets_klocka:+.1f} s")
        else:
            punkter.append("Protokollet saknar klockslag; synken går direkt mot videotid.")
        block += [("h", 3, f"Synk av {os.path.basename(synk.fil)}"), ("l", punkter + synk.avvikelser)]
    fel = []
    for a in anfall:
        if a.anmarkningar:
            t = match.klippt(a.tidpunkt if a.tidpunkt is not None else a.slut)
            fel.append(f"{utdata.tidtext(t, 0) or '?'} H{a.halvlek} {(a.lag or '?').upper()}: "
                       f"{', '.join(a.anmarkningar)}")
    if fel and appanfall:
        block += [("h", 3, "Att kontrollera (tid i klippt fil)"), ("l", fel)]
    return block


def kor(a: argparse.Namespace) -> dict:
    stam = re.sub(r"_(protokoll\.csv|klippt\.mp4|paket)$", "", os.path.realpath(a.stam))
    bas = os.path.basename(stam)
    protokoll, klippt = f"{stam}_protokoll.csv", f"{stam}_klippt.mp4"
    if not os.path.isfile(protokoll):
        raise FileNotFoundError(f"Protokollet finns inte: {protokoll}")
    har_video = os.path.isfile(klippt)
    if not har_video and not a.utan_video:
        raise FileNotFoundError(f"Den klippta filen finns inte: {klippt} (eller ange --utan-video)")
    ut = os.path.realpath(a.utkatalog or f"{stam}_paket")
    video_ut = os.path.join(ut, f"{bas}_paket.mp4")
    if os.path.realpath(video_ut) == os.path.realpath(klippt):
        raise ValueError("Paketet får inte skriva över den klippta filen.")

    schema = las_schema()
    rader = las_protokoll(protokoll)
    exporter = [las_export(f) for f in a.taggar]
    profixio = {e.match["profixio"] for e in exporter if e.match.get("profixio")}
    handelser = _json(f"{stam}_handelser.json")
    if profixio and handelser.get("match_id") and profixio != {handelser["match_id"]}:
        raise ValueError(f"Exportfilen gäller Profixio-match {sorted(profixio)}, inte {handelser['match_id']}.")
    vi_val = {e.match["vi"] for e in exporter}
    if a.vi:
        vi = a.vi
    elif len(vi_val) > 1:
        raise ValueError("Exportfilerna anger olika lag som VI. Välj med --vi.")
    elif vi_val:
        vi = vi_val.pop()
    else:
        raise ValueError("Ange --vi hemma eller --vi borta när ingen exportfil ges.")

    lag = sorted({r.lag for r in rader if r.lag})
    if a.lag:
        hemma, borta = (x.strip() for x in a.lag.split(","))
    else:
        hemma = hemmalag(rader)
        borta = next((x for x in lag if x != hemma), None)
    if not hemma or not borta or not {hemma, borta} >= set(lag):
        raise ValueError(f"Kan inte avgöra hemma- och bortalag bland {lag}. Ange --lag HEMMA,BORTA.")

    langd = klipp.langd(klippt) if har_video else None
    delar = delar_ur_protokoll(rader, langd, _kapitelstart(klippt, "Halvlek 2") if har_video else None)
    langd = langd or delar[-1].klippt_start + delar[-1].langd
    match = paketfiler.Match(delar, hemma, borta, vi, langd)

    s = sla_ihop(exporter, rader, delar, match.lag_av, schema)
    halvlek = int(handelser.get("halvlekslangd") or STANDARD_HALVLEK)
    klocka = Matchklocka(s.rader, delar, halvlek, _json(f"{stam}_tavla.json").get("avlasningar", ()))
    anfall, anmarkningar = bygg_anfall(s, delar, klocka, match.lag_av, schema)

    uppgifter = dict(exporter[0].match) if exporter else {"datum": bas[:10], "motstandare": "", "profixio": handelser.get("match_id")}
    uppgifter["vi"] = vi
    datum = uppgifter.get("datum") or bas[:10]
    titel = f"{hemma} – {borta} {datum}"

    os.makedirs(os.path.join(ut, "spellistor"), exist_ok=True)
    stam_ut = os.path.join(ut, f"{bas}_paket")

    def skriv(fil: str, text: str) -> None:
        with open(fil, "w", encoding="utf-8") as f:
            f.write(text)

    kapitel = paketfiler.kapitel(match, s.rader, s.taggar)
    if not a.utan_video:
        with klipp.arbetsmapp(ut) as mapp:
            skriv_video(klippt, kapitel, langd, video_ut, mapp)
    faser = harled(s.taggar + ([Tagg("halvtid", "stopp", "fas", start=delar[1].start, skapad="~")]
                               if len(delar) > 1 else []), schema)
    skriv(f"{stam_ut}.srt", paketfiler.srt(match, s.rader, s.taggar, faser, klocka,
                                           utvisningar(s.rader, match.lag_av)))

    listmapp = os.path.join(ut, "spellistor")
    for gammal in os.listdir(listmapp):
        if gammal.endswith(".xspf"):
            os.remove(os.path.join(listmapp, gammal))
    listor = paketfiler.spellistor(match, anfall, s.rader, s.taggar, schema)
    video_relativt = f"../{os.path.basename(video_ut)}"
    if a.utan_video:
        video_relativt = os.path.relpath(klippt, listmapp)
    for namn, klippen in listor.items():
        paketfiler.skriv_xspf(os.path.join(listmapp, paketfiler.filnamn(namn)), namn, video_relativt, klippen)

    block = nyckeltal.rapport(f"Nyckeltal {titel}", anfall, schema.zoner, match.namn,
                              _kvalitet(s, anfall, match, s.rader)
                              + ([("l", anmarkningar)] if anmarkningar else []))
    skriv(os.path.join(ut, "nyckeltal.md"), nyckeltal.markdown(block))
    skriv(os.path.join(ut, "nyckeltal.html"), nyckeltal.som_html(f"Nyckeltal {titel}", block))
    skriv(os.path.join(ut, "youtube.txt"), paketfiler.youtube(match, s.rader, s.taggar, titel))
    instanser = paketfiler.skriv_sportscode(f"{stam_ut}.xml", match, anfall, s.rader, s.taggar, schema)
    skriv(os.path.join(ut, "sammanslagen.json"), json.dumps(
        paketfiler.sammanslagen(match, uppgifter, os.path.basename(video_ut), s.rader, s.taggar, schema,
                                s.rattelser),
        ensure_ascii=False, indent=1))

    resultat = {
        "utkatalog": ut, "anfall": len(anfall), "kapitel": len(kapitel), "spellistor": len(listor),
        "instanser": instanser, "synk": s.synk, "flaggade": sum(r.flaggad for r in s.rader),
        "rattade": len(s.rattade_handelser), "borttagna": len(s.borttagna_handelser),
    }
    print(f"{len(exporter)} taggfiler, {len(anfall)} anfall, {len(kapitel)} kapitel, "
          f"{len(listor)} spellistor, {instanser} XML-instanser")
    for synk in s.synk:
        print(f"Synk {os.path.basename(synk.fil)}: {synk.inom_tolerans} av {synk.appmal} appmål "
              f"inom ±{TOLERANS_SYNK:.0f} s")
    print(f"Protokoll: {resultat['rattade']} rättade, {resultat['borttagna']} borttagna, "
          f"{resultat['flaggade']} fortfarande flaggade")
    if s.utan_tid:
        print(f"Obs: {s.utan_tid} taggar saknar videotid och är inte med")
    print(f"Utdata: {ut}")
    return resultat


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        kor(argument(argv))
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as fel:
        print(f"Fel: {fel}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
