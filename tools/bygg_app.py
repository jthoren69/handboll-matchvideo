#!/usr/bin/env python3
"""Bygger den publicerade appen: kopierar app/, ritar ikoner och versionsmärker filerna.

    python3 tools/bygg_app.py UTKATALOG

Ikonerna ritas här så att repot inte behöver innehålla bildfiler.
"""

import hashlib
import json
import shutil
import struct
import sys
import zlib
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
IKONSTORLEKAR = (180, 192, 512)

BAKGRUND = (15, 20, 25)
GUL = (255, 212, 59)
GRON = (47, 158, 68)


def ikon(storlek: int) -> bytes:
    """PNG med en stiliserad boll: gul cirkel med grön punkt i mitten."""
    mitt = (storlek - 1) / 2
    yttre, inre = storlek * 0.36, storlek * 0.15
    rader = bytearray()
    for y in range(storlek):
        rader.append(0)  # filtertyp: ingen
        for x in range(storlek):
            avstand = ((x - mitt) ** 2 + (y - mitt) ** 2) ** 0.5
            farg = BAKGRUND
            for radie, ny in ((yttre, GUL), (inre, GRON)):
                tackning = min(max(radie - avstand + 0.5, 0.0), 1.0)  # mjuk kant
                farg = tuple(round(f + (n - f) * tackning) for f, n in zip(farg, ny))
            rader.extend(farg)

    def block(typ: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + typ + data + struct.pack(">I", zlib.crc32(typ + data))

    huvud = struct.pack(">IIBBBBB", storlek, storlek, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + block(b"IHDR", huvud)
            + block(b"IDAT", zlib.compress(bytes(rader), 9)) + block(b"IEND", b""))


def _byt(fil: Path, gammalt: str, nytt: str) -> None:
    text = fil.read_text(encoding="utf-8")
    if text.count(gammalt) != 1:
        raise RuntimeError(f"{fil.name}: hittar inte platshållaren {gammalt!r}")
    fil.write_text(text.replace(gammalt, nytt), encoding="utf-8")


def bygg(ut: Path) -> str:
    ut = ut.resolve()
    if ut == APP or APP in ut.parents or ut in APP.parents:
        raise RuntimeError("Utkatalogen får inte överlappa app/.")
    if ut.exists() and any(ut.iterdir()) and not (ut / "sw.js").is_file():
        raise RuntimeError(f"{ut} innehåller annat än ett tidigare bygge.")
    shutil.rmtree(ut, ignore_errors=True)
    shutil.copytree(APP, ut)
    (ut / "ikoner").mkdir()
    for storlek in IKONSTORLEKAR:
        (ut / "ikoner" / f"ikon-{storlek}.png").write_bytes(ikon(storlek))

    filer = sorted(f for f in ut.rglob("*") if f.is_file() and f.name != "sw.js")
    summa = hashlib.sha256((APP / "sw.js").read_bytes())
    for fil in filer:
        summa.update(fil.relative_to(ut).as_posix().encode() + b"\0" + fil.read_bytes())
    version = summa.hexdigest()[:10]

    _byt(ut / "js" / "version.js", "'utveckling'", f"'{version}'")
    lista = ["./"] + [f"./{f.relative_to(ut).as_posix()}" for f in filer]
    _byt(ut / "sw.js", "/*VERSION*/'utveckling'", f"'{version}'")
    _byt(ut / "sw.js", "/*FILER*/[]", json.dumps(lista))
    return version


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        version = bygg(Path(argv[0]))
    except (OSError, RuntimeError) as fel:
        print(f"Fel: {fel}", file=sys.stderr)
        return 1
    print(f"Appen byggd i {argv[0]}, version {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
