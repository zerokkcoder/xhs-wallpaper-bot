from pathlib import Path
import unittest
from seo_metadata import metadata


class GrowthTests(unittest.TestCase):
    def test_pin_drafts(self):
        from pinterest_drafts import drafts
        pack = {"id":"pack-20261227-123456","waffo_environment":"prod","waffo_product_id":"PROD_1",
                "preview_urls":["a.webp"],"title_en":"One"}
        rows = list(drafts([pack,{**pack,"waffo_environment":"test"}]))
        self.assertEqual(len(rows),1)
        self.assertTrue(rows[0]["Link"].endswith("utm_source=pinterest&utm_medium=social&utm_content="+pack["id"]))

    def test_metadata(self):
        result = metadata({"tags":["pink glacier wallpaper"], "creative":{
            "palette":"pink, blue", "motifs":["Ice cave"]}})
        self.assertEqual(result, {"category":"nature","primary_keyword":"pink glacier wallpaper",
                                  "colors":["blue","pink"],"subjects":["ice cave"]})
        self.assertIsNone(metadata({})["category"])

    def test_schedules(self):
        daily=Path(".github/workflows/daily_wallpaper.yml").read_text("utf8")
        self.assertEqual(daily.count("- cron:"),5)
        self.assertEqual(daily.count("python main.py"),1)
        self.assertNotIn("python main.py",Path(".github/workflows/weekly_market.yml").read_text("utf8"))
