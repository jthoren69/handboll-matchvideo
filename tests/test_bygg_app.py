import json
import re
import tempfile
import unittest
from pathlib import Path

from tools import bygg_app


class ByggApp(unittest.TestCase):
    def test_bygget_cachar_alla_filer(self):
        with tempfile.TemporaryDirectory() as mapp:
            ut = Path(mapp) / "site"
            version = bygg_app.bygg(ut)
            sw = (ut / "sw.js").read_text(encoding="utf-8")
            lista = json.loads(re.search(r"const FILER = (\[.*?\]);", sw).group(1))
            filer = {f"./{f.relative_to(ut).as_posix()}" for f in ut.rglob("*") if f.is_file()}
            self.assertEqual(set(lista), filer - {"./sw.js"} | {"./"})
            self.assertIn(version, sw)
            self.assertIn(version, (ut / "js" / "version.js").read_text(encoding="utf-8"))
            self.assertTrue((ut / "ikoner" / "ikon-192.png").read_bytes().startswith(b"\x89PNG"))
            self.assertEqual(bygg_app.bygg(ut), version)  # samma innehåll, samma version

    def test_alla_importer_finns_och_inget_hamtas_utifran(self):
        for fil in bygg_app.APP.rglob("*"):
            if not fil.is_file():
                continue
            text = fil.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(src|href)=[\"']https?://|from [\"']https?://", fil.name)
            for namn in re.findall(r"from '(\./[^']+)'", text):
                self.assertTrue((fil.parent / namn).is_file(), f"{fil.name}: {namn}")

    def test_vagrar_tomma_fel_katalog(self):
        with tempfile.TemporaryDirectory() as mapp:
            (Path(mapp) / "viktig.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                bygg_app.bygg(Path(mapp))
            self.assertTrue((Path(mapp) / "viktig.txt").is_file())


if __name__ == "__main__":
    unittest.main()
