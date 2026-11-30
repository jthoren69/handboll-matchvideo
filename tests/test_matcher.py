import datetime as dt
import unittest

from matchvideo import matcher

KLUBB = "Provby"


def tidsstampel(datum):
    return int(dt.datetime.fromisoformat(datum + "T14:00").timestamp())


def matchrad(nummer, datum, hemma, borta, serie=5000, klubbar=(1, 2)):
    logotyper = "".join(f"<img src='/logos/gklubb/{k}' alt='Logo'/>" for k in klubbar)
    return (
        f'<li wire:key="listkamp_{nummer}" ><div x-data="{{ timestamp: {tidsstampel(datum)}, '
        f'f(e) {{ if (e > 1) return }} }}"><div href="/app/leagueid{serie}/match/{nummer}">'
        f"<!--[if BLOCK]><![endif]--><div>99</div><div>Lör</div><div>1 jan</div>"
        f"<div>14:00</div>{logotyper}<div>{hemma}</div><div>{borta}</div>"
        "<div>20</div><div>19</div></div></div></li>"
    )


def klubbsida(*lag):
    rader = "".join(
        f'<tr><td><a href="/app/lx/competition/leagueid{serie}/teams/{lagid}">{namn}</a></td>'
        f"<td>{tavling}</td><td>10</td></tr>"
        for serie, lagid, namn, tavling in lag
    )
    return f"<table>{rader}</table>"


class Tolkning(unittest.TestCase):
    def test_lagsida(self):
        sida = "<ul>" + matchrad(7, "2030-10-05", "Provby HK", "Åby IF Damer") + "</ul>"
        self.assertEqual(
            matcher.matcher_ur_lagsida(sida),
            [matcher.Spelad(7, "2030-10-05", "Provby HK", "Åby IF Damer", 5000, 1, 2)],
        )

    def test_klubbsida_valjer_damlag(self):
        sida = klubbsida((10, 1, "Provby HK", "Dam 2 (Damer)"), (11, 2, "Provby HK", "Herr 2"))
        self.assertEqual(matcher.lag_ur_klubbsida(sida), [(10, 1)])


class Mappning(unittest.TestCase):
    spelade = [
        matcher.Spelad(1, "2030-10-05", "Provby HK", "Åby IF"),
        matcher.Spelad(2, "2030-10-05", "Provby/Granne HK", "Sjöstadens SK"),
        matcher.Spelad(3, "2030-11-02", "Norra Dalen HK", "Provby HK Damer"),
    ]

    def mappa(self, namn):
        return matcher.mappa(namn, self.spelade, KLUBB)

    def test_valjer_ratt_av_tva_samma_dag(self):
        self.assertEqual(self.mappa("2030-10-05_Provby-HK-Aby_ab1.mp4").matchnummer, 1)
        m = self.mappa("2030-10-05_Provby-Granne-HK-Sjostadens-SK_ab2.mp4")
        self.assertEqual((m.matchnummer, m.motstandare, m.status), (2, "Sjöstadens SK", "hittad"))

    def test_bortamatch_och_borjan_av_ord(self):
        m = self.mappa("2030-11-02_Norra-Dalen-Provby_ab3.mp4")
        self.assertEqual((m.matchnummer, m.motstandare), (3, "Norra Dalen HK"))

    def test_fel_motstandare_ar_osaker(self):
        m = self.mappa("2030-11-02_Provby-Okand_ab4.mp4")
        self.assertEqual((m.matchnummer, m.status), (None, "osäker"))

    def test_saknas(self):
        self.assertEqual(self.mappa("2030-12-24_Provby-Aby_ab5.mp4").status, "saknas")

    def test_komplettera_via_motstandarklubb(self):
        spelade = [matcher.Spelad(1, "2030-10-05", "Provby HK", "Åby IF", 5000, 1, 2)]
        sidor = {
            matcher.KLUBBSIDA.format(2): klubbsida((5100, 8, "Åby IF", "Dam 3 (Damer)")),
            matcher.LAGSIDA.format(5100, 8): matchrad(
                9, "2030-10-12", "Provby/Granne HK", "Åby IF", 5100
            ),
        }
        gammal, matcher.PAUS = matcher.PAUS, 0
        try:
            video = "2030-10-12_Provby-Granne-Aby_ab6.mp4"
            alla = matcher.komplettera(
                [video], spelade, KLUBB, hamta=sidor.__getitem__, logg=lambda _: None
            )
        finally:
            matcher.PAUS = gammal
        self.assertEqual(matcher.mappa(video, alla, KLUBB).matchnummer, 9)


if __name__ == "__main__":
    unittest.main()
