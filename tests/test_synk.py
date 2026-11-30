import unittest

from matchvideo import synk
from matchvideo.ljud import jubelstart
from matchvideo.profixio import Handelse, Match
from matchvideo.tavla import Avlasning

LANGD = 600  # kort påhittad halvlek


def avlasningar(forlopp):
    """forlopp: (sekunder i video, klockan vid start, 1 om den går annars 0)."""
    ut, t = [], 0.0
    for langd, klocka, takt in forlopp:
        for i in range(int(langd * 2)):
            ut.append(Avlasning(t, 1, klocka + int(i / 2) * takt, 0, 0))
            t += 0.5
    return ut


def handelse(nr, sekund, typ="utvisning", hemma=0, borta=0):
    return Handelse(nr, 1, sekund, typ, typ, "hemma", "7", hemma, borta)


class Synk(unittest.TestCase):
    def setUp(self):
        # Före match 20 s. Går till 100, står 30 s på 100, backar till 95,
        # går till 200, hoppar till 230 och går till slut.
        self.prov = avlasningar(
            [(20, 0, 0), (100, 0, 1), (30, 100, 0), (105, 95, 1), (370, 230, 1), (10, 600, 0)]
        )
        self.halvlek = synk.bygg_halvlek(self.prov, 1, LANGD)

    def test_start(self):
        self.assertAlmostEqual(self.halvlek.start, 20, delta=0.5)

    def test_forsta_tillfallet_nar_klockan_backat(self):
        kandidater = self.halvlek.kandidater(98)
        self.assertEqual(len(kandidater), 2)
        self.assertAlmostEqual(kandidater[0][0], 118, delta=0.6)
        self.assertAlmostEqual(kandidater[1][0], 153, delta=0.6)

    def test_hopp_framat(self):
        tid, anmarkning = self.halvlek.kandidater(215)[0]
        self.assertAlmostEqual(tid, 255, delta=1.0)  # senast när hoppet syns
        self.assertIn("hoppade", anmarkning)

    def test_malet_valjer_tillfalle_efter_stallningen(self):
        mal = [handelse(i, s, "mal", i, 0) for i, s in enumerate((30, 50, 98), 1)]
        byten = {(1, 1, 0): 56.0, (1, 2, 0): 76.0, (1, 3, 0): 159.0}
        resultat = synk.synka(Match(1, LANGD, mal), {1: self.halvlek}, byten)
        self.assertAlmostEqual(resultat[2].videotid, 150, delta=1.0)

    def test_avvikelse_flaggas(self):
        mal = [handelse(i, 20 * i, "mal", i, 0) for i in range(1, 5)]
        byten = {(1, i, 0): 20 + 20 * i + 5 for i in range(1, 4)}
        byten[(1, 4, 0)] = 20 + 80 + 20
        resultat = synk.synka(Match(1, LANGD, mal), {1: self.halvlek}, byten)
        self.assertEqual([s.flaggad for s in resultat], [False, False, False, True])
        self.assertIn("AVVIKELSE", resultat[3].kommentar)

    def test_jubel_flyttar_malet(self):
        niva = [40.0] * 6000
        niva[675:700] = [60.0] * 25
        mal = [handelse(1, 50, "mal", 1, 0)]
        s = synk.synka(Match(1, LANGD, mal), {1: self.halvlek}, {(1, 1, 0): 75.0}, ljudnivaer=niva)[0]
        self.assertAlmostEqual(s.videotid, 67.5 + synk.JUBEL_FORSKJUTNING, delta=0.2)
        self.assertTrue(s.justerad)

    def test_tyst_ger_klocktiden(self):
        mal = [handelse(1, 50, "mal", 1, 0)]
        s = synk.synka(
            Match(1, LANGD, mal), {1: self.halvlek}, {(1, 1, 0): 75.0}, ljudnivaer=[40.0] * 6000
        )[0]
        self.assertAlmostEqual(s.videotid, 70 + synk.STANDARD_FORSKJUTNING, delta=0.6)
        self.assertFalse(s.justerad)
        self.assertIsNone(jubelstart([40.0] * 100, 0, 10))

    def test_lopande_klocka_med_kvarstaende_halvlekssiffra(self):
        # Före match, halvlek 1 till 600, paus 120 s på 600, halvlek 2 till 1200.
        prov = avlasningar(
            [(20, 0, 0), (601, 0, 1), (120, 600, 0), (600, 601, 1), (30, 1200, 0)]
        )
        halvlekar, anmarkningar = synk.bygg_halvlekar(prov, LANGD)
        self.assertIn("löpande klocka", anmarkningar)
        self.assertAlmostEqual(halvlekar[1].start, 20, delta=1.0)
        self.assertAlmostEqual(halvlekar[2].start, 740, delta=1.5)
        self.assertAlmostEqual(halvlekar[2].kandidater(100)[0][0], 840, delta=1.5)

    def test_lopande_klocka_utan_stopp_delas_vid_halvlekssiffran(self):
        prov = [Avlasning(t / 2, 1 if t < 1400 else 2, t // 2, 0, 0) for t in range(2600)]
        halvlekar, _ = synk.bygg_halvlekar(prov, LANGD)
        self.assertAlmostEqual(halvlekar[1].slut, 700, delta=1.5)  # där siffran byter
        self.assertAlmostEqual(halvlekar[2].kandidater(300)[0][0], 900, delta=1.5)
        self.assertAlmostEqual(halvlekar[2].slut, 1299.5, delta=1.0)

    def test_bekraftade_mal(self):
        mal = [handelse(1, 50, "mal", 1, 0), handelse(2, 80, "mal", 2, 0)]
        resultat = synk.synka(Match(1, LANGD, mal), {1: self.halvlek}, {(1, 1, 0): 75.0})
        self.assertEqual(synk.bekraftade_mal(resultat, {(1, 1, 0): 75.0}), (1, 2))

    def test_klocka_som_nollstalls_ar_inte_lopande(self):
        prov = avlasningar(
            [(20, 0, 0), (601, 0, 1), (60, 600, 0), (500, 0, 1), (100, 500, 1), (60, 0, 0)]
        )
        halvlekar, anmarkningar = synk.bygg_halvlekar(prov, LANGD)
        self.assertNotIn("löpande klocka", anmarkningar)
        self.assertIn(1, halvlekar)

    def test_sen_klockstart_och_nollning_efter_slut(self):
        # Klockan står på noll 200 s och sätts sedan igång på 4:00 (match startad vid 60 s).
        prov = avlasningar([(300, 0, 0), (361, 240, 1), (100, 0, 0)])
        halvlek = synk.bygg_halvlek(prov, 1, LANGD)
        self.assertAlmostEqual(halvlek.start, 60, delta=1.0)
        self.assertAlmostEqual(halvlek.kandidater(180)[0][0], 240, delta=1.5)
        self.assertAlmostEqual(halvlek.kandidater(300)[0][0], 360, delta=1.5)
        self.assertAlmostEqual(halvlek.slut, 660, delta=1.5)

    def test_video_som_borjar_mitt_i_halvleken(self):
        prov = avlasningar([(500, 100, 1), (60, 0, 0)])
        halvlek = synk.bygg_halvlek(prov, 1, LANGD)
        self.assertEqual(halvlek.start, 0)
        self.assertAlmostEqual(halvlek.kandidater(300)[0][0], 200, delta=0.6)

    def test_blinkande_nolla_i_pausen_ar_inte_avspark(self):
        prov = avlasningar([(30, 600, 0), (1, 0, 0), (60, 600, 0), (10, 0, 0), (600, 0, 1)])
        andra = [Avlasning(a.t, 2, a.klocka, 0, 0) for a in prov]
        halvlek = synk.bygg_halvlek(andra, 2, LANGD)
        self.assertAlmostEqual(halvlek.start, 101, delta=1.0)

    def test_halvlekssiffran_kvar_pa_ett(self):
        prov = avlasningar([(20, 0, 0), (600, 0, 1), (60, 600, 0), (60, 0, 0), (600, 0, 1)])
        halvlekar, anmarkningar = synk.bygg_halvlekar(prov, LANGD)
        self.assertAlmostEqual(halvlekar[1].start, 20, delta=1.0)
        self.assertAlmostEqual(halvlekar[2].start, 740, delta=1.0)
        self.assertEqual(len(halvlekar[1].kandidater(300)), 1)
        self.assertIn("halvlekssiffran står kvar på 1", anmarkningar)

    def test_stallning_som_aldrig_uppdateras(self):
        mal = [handelse(i, 20 * i, "mal", i, 0) for i in range(1, 5)]
        match = Match(1, LANGD, mal)
        byten = {(1, 0, 0): 0.0}
        self.assertFalse(synk.stallningen_uppdateras(match, byten))
        resultat = synk.synka(match, {1: self.halvlek}, byten)
        self.assertEqual([s.flaggad for s in resultat], [False] * 4)

    def test_halvlek_ur_videotid_for_stallningen(self):
        prov = [Avlasning(t / 2, 1, 0, 1 if t < 20 else 2, 0) for t in range(40)]
        andra = synk.Halvlek(2, 10.0, 20.0, [])
        byten = synk.stallningsbyten(prov, {2: andra})
        self.assertEqual(byten, {(1, 1, 0): 0.0, (2, 2, 0): 10.0})

    def test_manuell_referens(self):
        match = Match(1, LANGD, [handelse(1, 50, "mal", 1, 0), handelse(2, 80)])
        halvlek = synk.manuell_halvlek(match, 1, 300.0)
        resultat = synk.synka(match, {1: halvlek}, {})
        self.assertEqual([round(s.videotid) for s in resultat], [300, 330])
        self.assertTrue(all(s.justerad for s in resultat))


if __name__ == "__main__":
    unittest.main()
