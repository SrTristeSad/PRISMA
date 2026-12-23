import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import acervo


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.db = json.loads(acervo.CATALOG.read_text(encoding="utf-8"))

    def test_export_matches_catalog(self):
        self.assertEqual(acervo.EXPORT.read_text(encoding="utf-8"), acervo.export_text(self.db))
        totals = acervo.validate(self.db)
        self.assertGreater(totals["eventos"], 0)
        self.assertLess(totals["fontes"], totals["resumos"])

    def test_idempotent_import(self):
        self.assertEqual(acervo.import_samples(copy.deepcopy(self.db)), self.db)

    def test_source_normalization_and_date(self):
        url = "https://ge.globo.com/noticia/2024/08/01/teste.ghtml"
        self.assertEqual(acervo.canonical_url(url.replace("/noticia", "/google/amp/noticia")+"?x=1"), url)
        self.assertEqual(acervo.date_hint(url), "2024-08-01")
        self.assertIsNone(acervo.date_hint(url.replace("08/01","02/31")))
        self.assertIsNone(acervo.date_hint("https://ge.globo.com/jogo/01-08-2024/partida"))
        with self.assertRaises(ValueError):
            acervo.canonical_url("https://ge.globo.com.example.org/noticia")

    def test_orphan_and_duplicate_rejected(self):
        broken = copy.deepcopy(self.db)
        broken["registros"][0]["fonte_id"] = "nao-existe"
        with self.assertRaises(ValueError):
            acervo.validate(broken)
        broken = copy.deepcopy(self.db)
        broken["fontes"].append(broken["fontes"][0])
        with self.assertRaises(ValueError):
            acervo.validate(broken)

    def test_no_invented_publication_date(self):
        for s in self.db["fontes"]:
            if s["verificacao"] == "metadados-pendentes":
                self.assertIsNone(s["data_publicacao"])


if __name__ == "__main__":
    unittest.main()
