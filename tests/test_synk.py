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

    def test_manuell_referens(self):
        match = Match(1, LANGD, [handelse(1, 50, "mal", 1, 0), handelse(2, 80)])
        halvlek = synk.manuell_halvlek(match, 1, 300.0)
        resultat = synk.synka(match, {1: halvlek}, {})
        self.assertEqual([round(s.videotid) for s in resultat], [300, 330])
        self.assertTrue(all(s.justerad for s in resultat))


if __name__ == "__main__":
    unittest.main()
