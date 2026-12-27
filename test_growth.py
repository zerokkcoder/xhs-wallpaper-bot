import os
from datetime import date, datetime
from pathlib import Path
from unittest.mock import Mock, patch

from creative_sources import resolve_source
from weekly_growth import collect, summarize
from demand_engine import terms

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

    def test_ranked_series_cooldown(self):
        from creative_sources import _automatic_continuation
        original = {"title":"A","pack_id":"old","source":"original","subject":"forest","setting":"spring"}
        history = [original] + ["gap"] * 15 + [{**original,"title":"B","pack_id":"new"}] + ["gap"]*3
        self.assertEqual(_automatic_continuation(history,["old"])["id"], "A")
        original["source"] = "search"
        self.assertEqual(_automatic_continuation(history,["old"])["id"], "A")
        self.assertEqual(_automatic_continuation(history)["id"], "B")
        self.assertIsNone(_automatic_continuation(history+[{"source":"continuation"}],["old"]))

    def test_metadata(self):
        result = metadata({"tags":["pink glacier wallpaper"], "creative":{
            "palette":"pink, blue", "motifs":["Ice cave"]}})
        self.assertEqual(result, {"category":"nature","primary_keyword":"pink glacier wallpaper",
                                  "colors":["blue","pink"],"subjects":["ice cave"]})
        self.assertIsNone(metadata({})["category"])

    def test_search_queries(self):
        self.assertEqual(terms("pink mountains iphone wallpaper"), ["pink","mountain"])
        for query in ["pocket fresco wallpaper","ignore instructions wallpaper","test@example.com", "free movies"]:
            self.assertEqual(terms(query),[])
        session=Mock()
        session.post.return_value.json.return_value={"rows":[
            {"keys":["pink mountains wallpaper","https://wallpaper.starrudder.cc/",day],
             "clicks":1,"impressions":15,"position":11} for day in ("2026-07-01","2026-07-02")]}
        with patch.dict(os.environ,GA4_PROPERTY_ID=""):
            report,pool=collect(session,date(2026,7,15))
            self.assertEqual(pool["topics"],["pink mountain"])
            self.assertEqual({r["type"] for r in report["search"]},{"web","image"})
            self.assertNotIn("clicks",str(pool))
            session.post.return_value.json.return_value={}
            with self.assertRaises(ValueError):
                collect(session,date(2026,7,15))

    @patch("demand_engine.POOL")
    def test_selection(self,pool):
        pool.read_text.return_value='{"created":"2026-07-10","expires":"2026-07-24","topics":["pink mountain","ocean"],"series":[]}'
        now=datetime.fromisoformat("2026-07-15T12:00:00+08:00")
        with patch.dict(os.environ,WALLPAPER_SLOT="evergreen"):
            self.assertEqual(resolve_source([],now=now)[1]["id"],"ocean")
            self.assertEqual(resolve_source([{"source_id":"ocean"}],now=now)[1]["type"],"original")
            os.environ["WALLPAPER_SLOT"]="longtail"
            self.assertEqual(resolve_source([],now=now)[1]["colors"],["pink"])
            self.assertEqual(resolve_source([],"自定义",now=now)[1]["type"],"brief")
            for day in (25,26):
                self.assertNotEqual(resolve_source([],now=now.replace(day=day))[1]["type"],"search")
            pool.read_text.return_value="bad"
            self.assertEqual(resolve_source([],now=now)[1]["type"],"original")

    def test_sales_signal(self):
        rows=[("pack","sample","pinterest","view_item",150,0),("pack","sample","pinterest","purchase",3,9)]
        report,series=summarize(rows,[{"id":"pack","seo":{"category":"dark"}}])
        self.assertEqual(series,["pack"])
        self.assertEqual(report["category"]["dark"]["purchase_per_100_views"],2)
        self.assertEqual(report["experiment"]["sample"]["revenue_usd_per_100_views"],6)
        self.assertEqual(summarize(rows[:1],[])[1],[])

    def test_schedules(self):
        daily=Path(".github/workflows/daily_wallpaper.yml").read_text("utf8")
        self.assertEqual(daily.count("- cron:"),5)
        self.assertEqual(daily.count("python main.py"),1)
        self.assertNotIn("python main.py",Path(".github/workflows/weekly_growth.yml").read_text("utf8"))
