import unittest

from matchvideo import tavla
from matchvideo.mallar import MALLAR

GLYFER = {}
for siffra, rader in MALLAR:
    GLYFER.setdefault(siffra, rader)


def bygg_bild(hemma, borta, klocka, halvlek):
    """Ritar en påhittad resultattavla med mallsiffrorna."""
    bild = bytearray([128]) * tavla.BILDSTORLEK

    def satt(x, y, v):
        bild[(y - tavla.UTSNITT_Y) * tavla.UTSNITT_B + (x - tavla.UTSNITT_X)] = v

    for x0, x1, farg in ((60, 116, 255), (116, 197, 20), (197, 256, 255),
                         (256, 379, 20), (379, 420, 255)):
        for y in range(40, 82):
            for x in range(x0, x1):
                satt(x, y, farg)

    def rita(text, x, bakgrund, forgrund):
        for tecken in text:
            if tecken == ":":
                for y in (58, 59, 65, 66):
                    for dx in range(3):
                        satt(x + 3 + dx, y, forgrund)
            else:
                for r, rad in enumerate(GLYFER[tecken]):
                    for k, niva in enumerate(rad):
                        v = bakgrund + (forgrund - bakgrund) * int(niva, 16) // 15
                        satt(x + k, 55 + r, v)
            x += 11

    rita(str(hemma), 136 - 11 * len(str(hemma)) // 2, 20, 235)
    rita(str(borta), 176 - 11 * len(str(borta)) // 2, 20, 235)
    rita(klocka, 292, 20, 235)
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

    def test_ingen_tavla(self):
        a = tavla.las_bild(bytes([128]) * tavla.BILDSTORLEK, 2.0)
        self.assertEqual(a, tavla.Avlasning(2.0))


if __name__ == "__main__":
    unittest.main()
