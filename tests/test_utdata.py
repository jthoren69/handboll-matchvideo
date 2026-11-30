import csv
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from matchvideo import klipp, profixio, utdata
from matchvideo.profixio import Handelse
from matchvideo.synk import Synkad

LAG = ("AAA", "BBB")
DELAR = [klipp.Del(100, 200, 0, 100), klipp.Del(300, 400, 100, 100)]


def synkad(nr, videotid, typ="mal"):
    h = Handelse(nr, 1, 60 * nr, typ, typ, "hemma", "7", nr, 0, spelare="Testspelare")
    return Synkad(h, videotid)


def pahittad_sida():
    data = {
        "kampId": 1,
        "periodLen": 30,
        "showsTotalTime": True,
        "resyncUrl": "https://example.invalid/api?" + "signature=" + "0" * 40,
        "events": [
            {"id": 2, "period": 2, "time": "31:05", "side": "away", "name": "Mål", "isGoal": True,
             "scoreH": "0", "scoreA": "1", "playerNo": "9", "playerName": "Testspelare Å"},
        ],
    }
    text = json.dumps(data).replace("\\", "\\\\").replace('"', "\\u0022")
    return f"<div x-data=\"matchLive(JSON.parse('{text}'))\"></div>"


class Profixio(unittest.TestCase):
    def test_tolkar_sidan_utan_namn_och_lank(self):
        match = profixio.tolka_sida(pahittad_sida())
        h = match.handelser[0]
        self.assertEqual((h.halvlek, h.sekund, h.typ, h.sida), (2, 65, "mal", "borta"))
        self.assertEqual(h.spelare, "")
        with tempfile.TemporaryDirectory() as mapp:
            fil = os.path.join(mapp, "h.json")
            profixio.spara(match, fil)
            with open(fil, encoding="utf-8") as f:
                sparat = f.read()
        self.assertNotIn("signature", sparat)
        self.assertNotIn("Testspelare", sparat)

    def test_namn_bara_pa_begaran(self):
        match = profixio.tolka_sida(pahittad_sida(), med_namn=True)
        self.assertEqual(match.handelser[0].spelare, "Testspelare Å")


class Utdata(unittest.TestCase):
    synkade = [synkad(1, 150), synkad(2, 152), synkad(3, 250), synkad(4, 350, "timeout")]

    def test_klippt_tid(self):
        self.assertEqual(klipp.klippt_tid(DELAR, 150), 50)
        self.assertEqual(klipp.klippt_tid(DELAR, 350), 150)
        self.assertIsNone(klipp.klippt_tid(DELAR, 250))

    def test_kapitel(self):
        kapitel = utdata.kapitellista(self.synkade, DELAR, [(1, 130), (2, 330)], LAG)
        self.assertEqual([t for t, _ in kapitel], [0, 50, 52, 100, 150])
        text = utdata.kapitelmetadata([(0, "a=b;c")], 10)
        self.assertIn("title=a\\=b\;c", text)
        self.assertNotIn("Testspelare", str(kapitel))

    def test_srt_overlappar_inte(self):
        text = utdata.srt(self.synkade, DELAR, LAG)
        self.assertIn("00:00:50,000 --> 00:00:51,999", text)
        self.assertIn("AAA 1–0 BBB", text)
        self.assertNotIn("Testspelare", text)

    def test_csv_och_xml(self):
        with tempfile.TemporaryDirectory() as mapp:
            fil = os.path.join(mapp, "p.csv")
            for med_namn in (False, True):
                utdata.skriv_csv(fil, self.synkade, DELAR, LAG, 1800, med_namn)
                with open(fil, encoding="utf-8-sig") as f:
                    rader = list(csv.DictReader(f, delimiter=";"))
                self.assertEqual("namn" in rader[0], med_namn)
            self.assertEqual(rader[2]["videotid_klippt"], "")
            xml = os.path.join(mapp, "t.xml")
            utdata.skriv_xml(xml, self.synkade, DELAR, LAG, 200)
            instanser = ET.parse(xml).getroot().findall("ALL_INSTANCES/instance")
            self.assertEqual(len(instanser), 3)
            self.assertEqual(instanser[0].findtext("start"), "35.00")
            self.assertEqual(instanser[0].findtext("end"), "55.00")
            with open(xml, encoding="utf-8") as f:
                self.assertNotIn("Testspelare", f.read())

    def test_formler_oskadliggors(self):
        self.assertEqual(utdata._saker_cell("=1+1"), "'=1+1")


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg saknas")
class Klippning(unittest.TestCase):
    def test_klipper_utan_omkodning_med_kapitel(self):
        with tempfile.TemporaryDirectory() as mapp:
            video = os.path.join(mapp, "in.mp4")
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=25:d=30",
                 "-f", "lavfi", "-i", "sine=d=30", "-c:v", "mpeg4", "-g", "50", "-c:a", "aac",
                 "-shortest", video],
                check=True,
            )
            delar = klipp.planera(video, [(5, 10), (19, 25)])
            self.assertAlmostEqual(delar[0].start, 4, delta=0.05)
            self.assertAlmostEqual(delar[1].start, 18, delta=0.05)
            ut = os.path.join(mapp, "ut.mp4")
            with klipp.arbetsmapp(mapp) as arbete:
                filer = klipp.klipp_delar(video, delar, arbete)
                klipp.satt_ihop(filer, utdata.kapitelmetadata([(0, "ett"), (6, "två")], 13), ut)
            self.assertAlmostEqual(klipp.langd(ut), 13, delta=0.3)
            kapitel = subprocess.run(
                ["ffprobe", "-v", "error", "-show_chapters", "-of", "json", ut],
                capture_output=True, text=True, check=True,
            ).stdout
            self.assertEqual(len(json.loads(kapitel)["chapters"]), 2)


if __name__ == "__main__":
    unittest.main()
