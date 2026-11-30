import unittest

from matchvideo import tavla
from matchvideo.mallar import MALLAR, MALLAR_AELDRE_KLOCKA, MALLAR_SMA

GLYFER = {}
for siffra, rader in MALLAR:
    GLYFER.setdefault(siffra, rader)


def bygg_bild(hemma, borta, klocka, halvlek, klockglyfer=GLYFER):
    """Ritar en påhittad resultattavla med mallsiffrorna."""
    bild = bytearray([128]) * tavla.BILDSTORLEK

    def satt(x, y, v):
        bild[(y - tavla.UTSNITT_Y) * tavla.UTSNITT_B + (x - tavla.VANSTER.x)] = v

    for x0, x1, farg in ((60, 116, 255), (116, 197, 20), (197, 256, 255),
                         (256, 379, 20), (379, 420, 255)):
        for y in range(40, 82):
            for x in range(x0, x1):
                satt(x, y, farg)

    def rita(text, x, bakgrund, forgrund, glyfer=GLYFER):
        for tecken in text:
            if tecken == ":":
                for y in (58, 59, 65, 66):
                    for dx in range(3):
                        satt(x + 3 + dx, y, forgrund)
            else:
                for r, rad in enumerate(glyfer[tecken]):
                    for k, niva in enumerate(rad):
                        v = bakgrund + (forgrund - bakgrund) * int(niva, 16) // 15
                        satt(x + k, 55 + r, v)
            x += 11

    rita(str(hemma), 136 - 11 * len(str(hemma)) // 2, 20, 235)
    rita(str(borta), 176 - 11 * len(str(borta)) // 2, 20, 235)
    rita(klocka, 292, 20, 235, klockglyfer)
    rita(str(halvlek), 394, 255, 117)
    return bytes(bild)


class Tavlan(unittest.TestCase):
    def test_laser_alla_siffror(self):
        for hemma, borta, klocka, halvlek in (
            (0, 1, "00:00", 1), (23, 45, "12:34", 2), (18, 9, "27:58", 1), (6, 7, "06:49", 2),
        ):
            a = tavla.las_bild(bygg_bild(hemma, borta, klocka, halvlek), 1.0)
            minuter, sekunder = map(int, klocka.split(":"))
            self.assertEqual(
                (a.hemma, a.borta, a.klocka, a.halvlek),
                (hemma, borta, minuter * 60 + sekunder, halvlek),
            )

    def test_aeldre_typsnitt_i_klockan(self):
        glyfer = dict(MALLAR_AELDRE_KLOCKA)
        for klocka in ("01:23", "45:06", "59:57", "38:49"):
            a = tavla.las_bild(bygg_bild(12, 7, klocka, 1, glyfer), 1.0)
            minuter, sekunder = map(int, klocka.split(":"))
            self.assertEqual((a.hemma, a.borta, a.klocka), (12, 7, minuter * 60 + sekunder))

    def test_centrerad_list_med_tonad_bakgrund(self):
        u = tavla.MITTEN
        glyfer = dict(MALLAR_SMA)
        bild = bytearray([60]) * tavla.BILDSTORLEK

        def satt(x, y, v):
            bild[(y - tavla.UTSNITT_Y) * tavla.UTSNITT_B + (x - u.x)] = v

        bakgrund = {x: 50 + (x % 40) for x in range(u.x, u.x + tavla.UTSNITT_B)}
        for x in bakgrund:
            for y in range(44, 78):
                satt(x, y, bakgrund[x])
        for x0, x1 in ((470, 508), (780, 811)):
            for x in range(x0, x1):
                for y in range(44, 78):
                    satt(x, y, 255)

        def rita(text, x, forgrund):
            for tecken in text:
                if tecken == ":":
                    for y in (57, 58, 63, 64):
                        for dx in range(2):
                            satt(x + 4 + dx, y, forgrund)
                else:
                    for r, rad in enumerate(glyfer[tecken]):
                        for k, niva in enumerate(rad):
                            grund = 255 if forgrund < 128 else bakgrund[x + k]
                            satt(x + k, 55 + r, grund + (forgrund - grund) * int(niva, 16) // 15)
                x += 10

        rita("17", 580, 240)
        rita("8", 622, 240)
        rita("45:09", 704, 240)
        rita("2", 787, 40)
        a = tavla.las_bild(bytes(bild), 3.0, u)
        self.assertEqual((a.hemma, a.borta, a.klocka, a.halvlek), (17, 8, 45 * 60 + 9, 2))
        self.assertFalse(tavla.tavla_syns(bytes(bild), tavla.VANSTER))

    def test_ingen_tavla(self):
        a = tavla.las_bild(bytes([128]) * tavla.BILDSTORLEK, 2.0)
        self.assertEqual(a, tavla.Avlasning(2.0))


if __name__ == "__main__":
    unittest.main()
