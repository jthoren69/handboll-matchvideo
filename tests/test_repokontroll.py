import tempfile
import unittest
from pathlib import Path

from tools.kontrollera_repo import kontrollera


class Repokontroll(unittest.TestCase):
    def test_hittar_otillatet_innehall(self):
        with tempfile.TemporaryDirectory() as mapp:
            rot = Path(mapp)
            (rot / "ok.py").write_text("x = 1\n", encoding="utf-8")
            (rot / "lank.md").write_text(
                "https://example.invalid/v.bin?" + "signature=" + "a1" * 20, encoding="utf-8"
            )
            (rot / "data.py").write_text(
                '{"player' + 'Name": "Någon Annan"}', encoding="utf-8"
            )
            fel = kontrollera(rot, ["ok.py", "lank.md", "data.py", "match.mp4"])
        self.assertEqual(len(fel), 3)
        self.assertNotIn("a1a1", " ".join(fel))


if __name__ == "__main__":
    unittest.main()
