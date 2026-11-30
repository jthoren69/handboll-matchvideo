"""Hela kedjan med en påhittad match och en genererad video."""

import contextlib
import csv
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from matchvideo import paket, taggar

KOLUMNER = ["handelse_id", "halvlek", "matchtid", "klockslag", "lag", "handelse", "trojnummer",
            "stallning", "videotid_original", "videotid_klippt", "justerad", "kommentar"]
START = datetime(2030, 1, 1, tzinfo=timezone.utc).timestamp()
# (halvlek, matchtid, lag, händelse, ställning, klippt tid)
RADER = [
    (1, "00:10", "AAA", "Mål", "1-0", 20), (1, "00:30", "BBB", "Mål", "1-1", 40),
    (1, "00:40", "BBB", "Utvisning", "1-1", 50), (1, "00:55", "AAA", "Mål", "2-1", 65),
    (2, "30:15", "BBB", "Mål", "2-2", 105), (2, "30:35", "AAA", "Mål", "3-2", 125),
    (2, "30:50", "BBB", "Time-out", "3-2", 140), (2, "31:05", "BBB", "Mål", "3-3", 155),
]
LANGD, HALVLEK_2 = 180, 90


def tid(t):
    return f"0:{t // 60:02d}:{t % 60:02d}.0"


def original(klippt):
    return klippt + (100 if klippt < HALVLEK_2 else 400)


def skriv_underlag(mapp):
    stam = os.path.join(mapp, "2030-01-01_prov")
    with open(f"{stam}_protokoll.csv", "w", encoding="utf-8-sig", newline="") as f:
        s = csv.writer(f, delimiter=";")
        s.writerow(KOLUMNER)
        for nr, (h, mt, lag, handelse, stallning, t) in enumerate(RADER, 1):
            s.writerow([nr, h, mt, "", lag, handelse, "7", stallning, tid(original(t)), tid(t), "ja", ""])
    kapitel = os.path.join(mapp, "kapitel.txt")
    Path(kapitel).write_text(
        ";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1\nSTART=0\nEND=90\ntitle=Halvlek 1\n"
        "[CHAPTER]\nTIMEBASE=1/1\nSTART=90\nEND=180\ntitle=Halvlek 2\n", encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-nostdin", "-y",
         "-f", "lavfi", "-i", f"testsrc=size=160x90:rate=5:duration={LANGD}",
         "-f", "lavfi", "-i", f"sine=frequency=440:duration={LANGD}",
         "-i", kapitel, "-map", "0", "-map", "1", "-map_chapters", "2",
         "-c:v", "mpeg4", "-c:a", "aac", f"{stam}_klippt.mp4"], check=True)
    return stam


def livefil(mapp):
    handelser = [(110, "anfall_vi", None), (121, "mal", "v6"), (141, "mal", "m6"),
                 (150, "tekniskt_fel", None), (158, "raddning", "9m"), (166, "mal", "h6"),
                 (168, "markering", None), (185, "stopp", None),
                 (495, "anfall_mot", None), (506, "mal", "kontring"), (526, "mal", None), (556, "mal", None)]
    lista = []
    for i, (t, kod, zon) in enumerate(handelser):
        lag = {121: "vi", 141: "mot", 166: "vi", 506: "mot", 526: "vi", 556: "mot"}.get(t)
        iso = datetime.fromtimestamp(START + t, timezone.utc).isoformat().replace("+00:00", "Z")
        lista.append({"id": f"l{i}", "kod": kod, "grupp": "x", "lag": lag, "zon": zon, "klockslag": iso,
                      "text": "<titta> på Testspelare" if kod == "markering" else "", "spelare": "Testspelare"})
    for t in lista:
        t["grupp"] = taggar.las_schema().koder[t["kod"]]["grupp"]
    fil = os.path.join(mapp, "live.json")
    Path(fil).write_text(json.dumps({
        "format": "handboll-taggar", "schemaversion": 1, "tidsbas": "klockslag",
        "session": {"id": "s", "lage": "live",
                    "match": {"datum": "2030-01-01", "motstandare": "Påhittade", "vi": "hemma"}},
        "taggar": lista,
    }), encoding="utf-8")
    return fil


def kor(*argument):
    ut, fel = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(ut), contextlib.redirect_stderr(fel):
        kod = paket.main(list(argument))
    return kod, ut.getvalue(), fel.getvalue()


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg saknas")
class Paketet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mapp = tempfile.TemporaryDirectory()
        cls.stam = skriv_underlag(cls.mapp.name)
        cls.original = Path(f"{cls.stam}_klippt.mp4").read_bytes()
        cls.kod, cls.ut, cls.fel = kor(cls.stam, livefil(cls.mapp.name))
        cls.paket = Path(f"{cls.stam}_paket")

    @classmethod
    def tearDownClass(cls):
        cls.mapp.cleanup()

    def las(self, namn):
        return (self.paket / namn).read_text(encoding="utf-8")

    def test_alla_filer_skapas_och_kallan_ar_orord(self):
        self.assertEqual(self.kod, 0, self.fel)
        for namn in ("2030-01-01_prov_paket.mp4", "2030-01-01_prov_paket.srt", "2030-01-01_prov_paket.xml",
                     "nyckeltal.md", "nyckeltal.html", "youtube.txt", "sammanslagen.json"):
            self.assertTrue((self.paket / namn).is_file(), namn)
        self.assertEqual(Path(f"{self.stam}_klippt.mp4").read_bytes(), self.original)
        self.assertEqual([f for f in os.listdir(self.paket) if f.startswith(".")], [])

    def test_kapitel_i_videon(self):
        ut = subprocess.run(["ffprobe", "-v", "error", "-show_chapters", "-of", "json",
                             str(self.paket / "2030-01-01_prov_paket.mp4")],
                            capture_output=True, text=True, check=True).stdout
        titlar = [k["tags"]["title"] for k in json.loads(ut)["chapters"]]
        self.assertIn("Halvlek 2", titlar)
        self.assertIn("Utvisning BBB nr 7", titlar)
        self.assertIn("Time-out BBB nr 7", titlar)
        self.assertIn("Mål AAA nr 7 (1–0)", titlar)
        self.assertTrue(any(t.startswith("Markering: ") for t in titlar))

    def test_spellistor(self):
        listor = sorted(os.listdir(self.paket / "spellistor"))
        for namn in ("Alla_mål_VI.xspf", "Alla_tekniska_fel_VI.xspf", "Alla_9_m-avslut_MOT.xspf",
                     "Markeringar.xspf", "Utvisningar.xspf", "Övertal_VI.xspf"):
            self.assertIn(namn, listor, listor)
        rot = ET.parse(self.paket / "spellistor" / "Alla_mål_VI.xspf").getroot()
        ns = {"x": "http://xspf.org/ns/0/", "v": "http://www.videolan.org/vlc/playlist/ns/0/"}
        spar = rot.findall("x:trackList/x:track", ns)
        self.assertEqual(len(spar), 3)
        self.assertEqual(spar[0].find("x:location", ns).text, "../2030-01-01_prov_paket.mp4")
        val = [o.text for o in spar[0].findall("x:extension/v:option", ns)]
        start, slut = (float(v.split("=")[1]) for v in val)
        self.assertTrue(start < 20 < slut, val)

    def test_rapporten(self):
        md = self.las("nyckeltal.md")
        self.assertIn("## VI (AAA)", md)
        self.assertRegex(md, r"\| Mål \| 3 \| 2 \| 1 \|")
        self.assertIn("Appmål inom ±5 s från protokollets mål: 6 av 6", md)
        self.assertIn("## Över- och undertal", md)
        self.assertNotIn("Testspelare gjorde", md)
        self.assertIn("<table>", self.las("nyckeltal.html"))

    def test_youtube(self):
        rader = self.las("youtube.txt").splitlines()
        self.assertTrue(rader[0].startswith("00:00 "))
        sek = [int(r.split()[0].split(":")[0]) * 60 + int(r.split()[0].split(":")[1]) for r in rader]
        self.assertTrue(all(b - a >= 10 for a, b in zip(sek, sek[1:])), sek)
        self.assertLessEqual(sek[-1], LANGD - 10)
        self.assertNotIn("Testspelare", "\n".join(rader))  # ingen fri text publiceras

    def test_undertext_och_xml(self):
        srt = self.las("2030-01-01_prov_paket.srt")
        self.assertRegex(srt, r"AAA 1–0 BBB   H1 \d\d:\d\d\nAnfall MOT · 6 mot 6")
        self.assertIn("6 mot 5", srt)
        rot = ET.parse(self.paket / "2030-01-01_prov_paket.xml").getroot()
        koder = {i.findtext("code") for i in rot.iter("instance")}
        self.assertEqual(koder, {r.findtext("code") for r in rot.iter("row")})
        self.assertIn("Anfall VI", koder)
        for i in rot.iter("instance"):
            self.assertLess(float(i.findtext("start")), float(i.findtext("end")))

    def test_sammanslagen_fil_gar_att_lasa_igen(self):
        export = taggar.las_export(str(self.paket / "sammanslagen.json"))
        self.assertEqual((export.tidsbas, export.videotyp), ("video", "klippt"))
        self.assertNotIn("\"spelare\"", self.las("sammanslagen.json"))
        kod, ut, fel = kor(self.stam, str(self.paket / "sammanslagen.json"),
                           "--utkatalog", os.path.join(self.mapp.name, "igen"), "--utan-video")
        self.assertEqual(kod, 0, fel)
        igen = Path(self.mapp.name, "igen", "nyckeltal.md").read_text(encoding="utf-8")
        huvud = lambda md: re.search(r"## VI \(AAA\)(.*?)## Avslut", md, re.S).group(1)
        self.assertEqual(huvud(igen), huvud(self.las("nyckeltal.md")))

    def test_rattelser_overlever_en_andra_runda(self):
        data = json.loads(self.las("sammanslagen.json"))
        per_id = {t["id"]: t for t in data["taggar"]}
        per_id["emp-2"].update(borttagen=True, andrad="2030-01-02T00:00:00Z")
        per_id["emp-4"].update(start=70.0, start_manuell=True, andrad="2030-01-02T00:00:00Z")
        fil = os.path.join(self.mapp.name, "rattad.json")
        Path(fil).write_text(json.dumps(data), encoding="utf-8")
        for nr in (1, 2):
            mal = os.path.join(self.mapp.name, f"runda{nr}")
            kod, ut, fel = kor(self.stam, fil, "--utkatalog", mal, "--utan-video")
            self.assertEqual(kod, 0, fel)
            self.assertIn("1 rättade, 1 borttagna", ut)
            self.assertNotIn("(1–1)", Path(mal, "youtube.txt").read_text(encoding="utf-8"))
            fil = os.path.join(mal, "sammanslagen.json")
            efter = {t["id"]: t for t in json.loads(Path(fil).read_text(encoding="utf-8"))["taggar"]}
            self.assertEqual((efter["emp-4"]["start"], efter["emp-2"]["borttagen"]), (70.0, True))

    def test_bara_protokoll(self):
        mal = os.path.join(self.mapp.name, "bara")
        kod, _, fel = kor(self.stam, "--vi", "borta", "--utan-video", "--utkatalog", mal)
        self.assertEqual(kod, 0, fel)
        self.assertIn("Inga taggade anfall", Path(mal, "nyckeltal.md").read_text(encoding="utf-8"))
        self.assertIn("## VI (BBB)", Path(mal, "nyckeltal.md").read_text(encoding="utf-8"))

    def test_fel_matchnummer_stoppas(self):
        kod, _, fel = kor(os.path.join(self.mapp.name, "finns-inte"))
        self.assertEqual(kod, 1)
        self.assertIn("Protokollet finns inte", fel)


if __name__ == "__main__":
    unittest.main()
