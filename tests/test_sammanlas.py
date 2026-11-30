import csv
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from matchvideo import sammanlas, taggar
from matchvideo.anfall import harled
from matchvideo.sammanlas import Matchklocka, bygg_anfall, delar_ur_protokoll, sla_ihop
from matchvideo.taggar import Export, Protokollrad, Tagg

SCHEMA = taggar.las_schema()
LAG = {"AAA": "vi", "BBB": "mot"}.get
START = datetime(2030, 1, 1, tzinfo=timezone.utc).timestamp()
FALL = Path(__file__).parent / "fall" / "anfall.json"


def rad(nr, halvlek, matchsek, typ, lag, original, ovrigt=3000, flaggad=False, nummer="7"):
    """Halvlek 1 börjar 200 s in i originalet; i den klippta filen är pausen borta."""
    klippt = original - (150 if halvlek == 1 else ovrigt - 2000)
    return Protokollrad(nr, halvlek, matchsek, typ, typ, lag, nummer, (0, 0), original, klippt,
                        None, flaggad, "x" if flaggad else "")


def protokoll():
    return [
        rad(1, 1, 60, "mal", "AAA", 300), rad(2, 1, 180, "mal", "BBB", 430),
        rad(3, 1, 300, "utvisning", "BBB", 560), rad(4, 1, 360, "mal", "AAA", 640),
        rad(5, 1, 600, "7m", "BBB", 900), rad(6, 1, 600, "7m_mal", "BBB", 915),
        rad(7, 2, 1860, "mal", "BBB", 3100), rad(8, 2, 1980, "mal", "AAA", 3230),
        rad(9, 2, 2100, "mal", "BBB", 3370), rad(10, 2, 2200, "timeout", "AAA", 3480, flaggad=True),
    ]


DELAR = delar_ur_protokoll(protokoll(), klippt_langd=3000, start_halvlek_2=1600)


def live(taggar_, c=100000.0, **kw):
    """Livefil vars klocka ligger c sekunder före originalvideons tid."""
    lista = [Tagg(f"l{i}", kod, SCHEMA.koder[kod]["grupp"], lag, klockslag=START + t + c, **extra)
             for i, (t, kod, lag, extra) in enumerate((x + ({},))[:4] for x in taggar_)]
    return Export("live.json", "s-live", "live", "klockslag", {"vi": "hemma"}, "klippt", 0.0, lista, **kw)


def efterhand(lista, videotyp="klippt"):
    return Export("efter.json", "s-efter", "efterhand", "video", {"vi": "hemma"}, videotyp, 0.0, lista)


MATCHEN = [
    (240, "anfall_vi", None), (301.5, "mal", "vi", {"zon": "v6"}), (431, "mal", "mot", {"zon": "m6"}),
    (470, "tekniskt_fel", "vi"), (520, "raddning", "mot", {"zon": "9m"}), (642, "mal", "vi", {"zon": "9m"}),
    (700, "stopp", None), (880, "anfall_mot", None), (901, "sjumeter", "mot"), (917, "mal", "mot"),
    (950, "anfall_mot", None),  # byter lag utan utfall
    (1100, "stopp", None),
    (3050, "anfall_mot", None), (3101, "mal", "mot", {"zon": "kontring"}), (3232, "mal", "vi"),
    (3300, "mal", "mot"),  # finns inte i protokollet
    (3371, "mal", "vi"),   # fel lag i appen
]


class Anfallsfall(unittest.TestCase):
    def test_samma_harledning_som_appen(self):
        for fall in json.loads(FALL.read_text(encoding="utf-8"))["fall"]:
            with self.subTest(fall["namn"]):
                lista = []
                for i, (t, kod, *extra) in enumerate(fall["taggar"]):
                    d = {"id": f"t{i}", "kod": kod, "start": t, **(extra[0] if extra else {})}
                    lista.append(taggar._tagg(d))
                ut = [[a.lag, a.start, a.slut, a.utfall, a.avslut] for a in harled(lista, SCHEMA)]
                self.assertEqual(ut, fall["anfall"])


class Inlasning(unittest.TestCase):
    def test_protokoll_utan_namn_och_fri_text(self):
        with tempfile.TemporaryDirectory() as mapp:
            fil = os.path.join(mapp, "p.csv")
            with open(fil, "w", encoding="utf-8-sig", newline="") as f:
                s = csv.writer(f, delimiter=";")
                s.writerow(["handelse_id", "halvlek", "matchtid", "klockslag", "lag", "handelse",
                            "trojnummer", "stallning", "videotid_original", "videotid_klippt",
                            "justerad", "kommentar", "namn"])
                s.writerow([1, 1, "01:00", "2030-01-01T10:00:00Z", "AAA", "Mål", "7", "1-0",
                            "0:05:00.0", "0:02:30.0", "ja",
                            "ställningen syns inte på tavlan; Testspelare gjorde det", "Testspelare Å"])
            (r,) = taggar.las_protokoll(fil)
        self.assertEqual((r.typ, r.matchsek, r.original, r.flaggad), ("mal", 60, 300.0, True))
        self.assertEqual(r.orsak, "ställningen syns inte på tavlan")
        self.assertIsNotNone(r.klockslag)
        self.assertNotIn("Testspelare", repr(r))
        self.assertEqual(taggar.hemmalag([r]), "AAA")

    def test_exportfil_kontrolleras(self):
        with tempfile.TemporaryDirectory() as mapp:
            fil = os.path.join(mapp, "t.json")
            for innehall, fel in (("{", "JSON"), ('{"format":"x"}', "ingen taggexport"),
                                  ('{"format":"handboll-taggar","schemaversion":9}', "stöds inte")):
                Path(fil).write_text(innehall, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, fel):
                    taggar.las_export(fil)


class Delarna(unittest.TestCase):
    def test_delar_ur_tidsparen(self):
        self.assertEqual([(d.start, d.klippt_start) for d in DELAR], [(150, 0), (2600, 1600)])
        self.assertEqual(sammanlas.original_tid(DELAR, 100), 250)
        self.assertEqual(sammanlas.original_tid(DELAR, 1700), 2700)
        self.assertEqual(sammanlas.halvlek_vid(DELAR, 2700), 2)


class Synk(unittest.TestCase):
    def test_livetaggar_hamnar_i_originalets_tid(self):
        s = sla_ihop([live(MATCHEN)], protokoll(), DELAR, LAG, SCHEMA)
        (synk,) = s.synk
        self.assertAlmostEqual(synk.forskjutning[1] - START, 100001.5, delta=1)
        per_id = {t.id: t for t in s.taggar}
        self.assertAlmostEqual(per_id["l0"].start, 238.5, delta=1.5)
        self.assertEqual((synk.appmal, synk.inom_tolerans), (8, 6))
        self.assertEqual(len(synk.avvikelser), 2)

    def test_protokollets_klockslag_redovisas(self):
        rader = protokoll()
        for r in rader:
            r.klockslag = START + r.original + 100004
        (synk,) = sla_ihop([live(MATCHEN)], rader, DELAR, LAG, SCHEMA).synk
        self.assertAlmostEqual(synk.mot_protokollets_klocka, 2.5, delta=1.5)

    def test_fel_match_avvisas(self):
        # Tre mål stämmer av en slump, fem hör inte hemma i protokollet.
        annan = [(301.5, "mal", "vi"), (431, "mal", "mot"), (642, "mal", "vi")]
        annan += [(t, "mal", "vi") for t in (40, 777, 1502, 1999, 2222)]
        with self.assertRaisesRegex(ValueError, "går inte att lita på"):
            sla_ihop([live(annan)], protokoll(), DELAR, LAG, SCHEMA)

    def test_for_fa_mal_ger_tydligt_fel(self):
        with self.assertRaisesRegex(ValueError, "minst tre mål"):
            sla_ihop([live(MATCHEN[:3])], protokoll(), DELAR, LAG, SCHEMA)


class Sammanslagning(unittest.TestCase):
    def test_efterhand_gar_fore_live(self):
        andrad = Tagg("l1", "raddning", "utfall", "vi", start=150.0, ursprung_lage="live", andrad="2030")
        borttagen = Tagg("l3", "tekniskt_fel", "utfall", "vi", start=320.0, ursprung_lage="live",
                         borttagen=True, andrad="2030")
        egen = Tagg("e1", "utanfor", "utfall", "mot", start=372.0, skapad="2030")  # original 522
        s = sla_ihop([efterhand([andrad, borttagen, egen]), live(MATCHEN)], protokoll(), DELAR, LAG, SCHEMA)
        per_id = {t.id: t for t in s.taggar}
        self.assertEqual((per_id["l1"].kod, per_id["l1"].start), ("raddning", 300.0))
        self.assertTrue(per_id["l3"].borttagen)
        self.assertTrue(per_id["l4"].borttagen)  # liveräddningen krockar med efterhandstaggen
        self.assertFalse(per_id["e1"].borttagen)
        self.assertEqual(s.ersatta_livetaggar, 1)

    def test_rattelser_av_protokollet(self):
        flyttad = Tagg("emp-4", "emp_mal", "emp", "vi", start=495.0, kalla="emp", handelse_id=4,
                       start_manuell=True, andrad="2030", status="rattad")
        borta = Tagg("emp-2", "emp_mal", "emp", "mot", start=280.0, kalla="emp", handelse_id=2,
                     borttagen=True, andrad="2030")
        godkand = Tagg("emp-10", "emp_timeout", "emp", "vi", start=1880.0, kalla="emp", handelse_id=10,
                       andrad="2030", status="kontrollerad")
        orord = Tagg("emp-1", "emp_mal", "emp", "vi", start=1.0, kalla="emp", handelse_id=1)
        s = sla_ihop([efterhand([flyttad, borta, godkand, orord])], protokoll(), DELAR, LAG, SCHEMA)
        per_id = {r.id: r for r in s.rader}
        self.assertEqual((per_id[4].original, per_id[4].klippt), (645.0, 495.0))
        self.assertNotIn(2, per_id)
        self.assertFalse(per_id[10].flaggad)
        self.assertEqual(per_id[1].original, 300)
        self.assertEqual((s.rattade_handelser, s.borttagna_handelser), ([4], [2]))


class Reglerna(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rader = protokoll()
        s = sla_ihop([live(MATCHEN)], rader, DELAR, LAG, SCHEMA)
        klocka = Matchklocka(s.rader, DELAR, 1800)
        cls.anfall, _ = bygg_anfall(s, DELAR, klocka, LAG, SCHEMA)

    def vid(self, tid):
        return min((a for a in self.anfall if a.tidpunkt is not None),
                   key=lambda a: abs(a.tidpunkt - tid))

    def test_malen_ar_protokollets(self):
        for lag, antal in (("vi", 3), ("mot", 4)):
            self.assertEqual(sum(a.lag == lag and a.resultat == "mal" for a in self.anfall), antal)

    def test_zonen_foljer_med_till_protokollets_mal(self):
        a = self.vid(300)
        self.assertEqual((a.handelse_id, a.zon, a.tidpunkt, a.kalla), (1, "v6", 300, "app"))

    def test_sjumeter_far_utfall_och_zon(self):
        a = self.vid(915)
        self.assertEqual((a.resultat, a.zon, a.sjumeter, a.handelse_id), ("mal", "7m", True, 6))

    def test_avvikelser_flaggas(self):
        text = [x for a in self.anfall for x in a.anmarkningar]
        self.assertIn("mål i appen saknas i protokollet", text)
        self.assertIn("anfall utan utfall", text)
        self.assertIn("mål utan taggat anfall", text)

    def test_overtal_under_utvisning(self):
        # Utvisningen mot BBB gäller matchtid 300–420, alltså fram till strax efter 640 s i videon.
        self.assertEqual(self.vid(640).spelare, (6, 5))
        self.assertEqual(self.vid(300).spelare, (6, 6))

    def test_halvlekar(self):
        self.assertEqual({a.halvlek for a in self.anfall if a.tidpunkt < 2000}, {1})
        self.assertEqual({a.halvlek for a in self.anfall if a.tidpunkt > 2000}, {2})


class Klockan(unittest.TestCase):
    def test_tavlan_gar_fore_protokollet(self):
        tavla = [{"t": 400.0, "klocka": 150}, {"t": 2700.0, "klocka": 20}]
        k = Matchklocka(protokoll(), DELAR, 1800, tavla)
        self.assertEqual(k.vid(401), 150)
        self.assertEqual(k.vid(2705), 1820)  # klockan börjar om i andra halvlek
        self.assertEqual(Matchklocka(protokoll(), DELAR, 1800).vid(365), 120)

    def test_rott_kort_med_utvisning_raknas_en_gang(self):
        rader = [rad(1, 1, 100, "utvisning", "AAA", 300), rad(2, 1, 100, "rodkort", "AAA", 300)]
        u = sammanlas.utvisningar(rader, LAG)
        self.assertEqual(u, [(100, "vi")])
        self.assertEqual(sammanlas.spelare_vid(219, u), (5, 6))
        self.assertEqual(sammanlas.spelare_vid(220, u), (6, 6))


if __name__ == "__main__":
    unittest.main()
