#!/usr/bin/env python3
"""Kontrollerar att inga videofiler, matchdata eller signerade länkar finns i git.

Går igenom alla filer som git följer. Spelarnamn kan inte kännas igen i fri text;
kontrollen fångar dem i filtyper och fält där matchdata brukar ligga.
"""

import re
import subprocess
import sys
from pathlib import Path

FORBJUDNA_ANDELSER = {
    ".mp4", ".mov", ".mkv", ".avi", ".ts", ".m4a", ".wav", ".part", ".raw",
    ".jpg", ".jpeg", ".png", ".gif", ".webp",
    ".csv", ".tsv", ".srt", ".vtt", ".xml", ".json", ".html", ".log", ".env",
}
MAX_STORLEK = 200_000  # byte
# Appens egna filer. Innehållet kontrolleras som vanligt.
TILLATNA = {"app/index.html", "app/kodschema.json", "tests/fall/anfall.json"}

MONSTER = {
    "signerad länk": re.compile(
        r"[?&;](?:signature|sig|token|expires|policy|key-pair-id|x-amz-signature"
        r"|x-amz-credential|hdnts|hmac)=[A-Za-z0-9%_.~+/-]{8,}",
        re.I,
    ),
    # Påhittade testnamn börjar med "Test".
    "spelarnamn i matchdata": re.compile(
        r"[\"'](?:playerName|assistName|spelare)[\"']\s*:\s*[\"'](?!Test)[^\"']+[\"']"
    ),
}


def kontrollera(rot: Path, filer) -> list:
    fel = []
    for namn in filer:
        fil = rot / namn
        if namn not in TILLATNA and (fil.suffix.lower() in FORBJUDNA_ANDELSER or fil.name == ".env"):
            fel.append(f"{namn}: filtypen får inte checkas in")
            continue
        if not fil.is_file():
            continue
        if fil.stat().st_size > MAX_STORLEK:
            fel.append(f"{namn}: större än {MAX_STORLEK} byte")
            continue
        data = fil.read_bytes()
        if b"\0" in data:
            fel.append(f"{namn}: binär fil")
            continue
        for radnummer, rad in enumerate(data.decode("utf-8", "replace").splitlines(), 1):
            for vad, monster in MONSTER.items():
                if monster.search(rad):
                    # Själva innehållet skrivs inte ut, så att det inte hamnar i CI-loggen.
                    fel.append(f"{namn}:{radnummer}: {vad}")
    return fel


def main() -> int:
    rot = Path(__file__).resolve().parent.parent
    utdata = subprocess.run(
        ["git", "-C", str(rot), "ls-files", "-z"], capture_output=True, check=True
    ).stdout
    filer = [f for f in utdata.decode().split("\0") if f]
    fel = kontrollera(rot, filer)
    for rad in fel:
        print(rad)
    print(f"{len(filer)} filer kontrollerade, {len(fel)} fel")
    return 1 if fel else 0


if __name__ == "__main__":
    sys.exit(main())
