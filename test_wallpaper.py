import os
from io import BytesIO
import unittest
from datetime import datetime
from unittest.mock import patch

from PIL import Image
from creative_sources import resolve_source
from image_studio import WallpaperBatch, render_lockscreen_preview
import trend_engine as plans


class WallpaperTests(unittest.TestCase):
    def test_wait_three_packs_before_reusing_an_original(self):
        original = dict(source="original", title="布鹿", subject="cloth deer", setting="courtyard")
        now = datetime.fromisoformat("2026-07-15T12:00:00+08:00")
        history = ["a", "b", original]
        self.assertEqual(resolve_source(history, now=now)[1]["type"], "original")
        self.assertEqual(resolve_source(history + ["c", "d", "e"], now=now)[1]["id"], "布鹿")
        self.assertIn("previous_work", resolve_source(history, "再画布鹿", now=now)[1])

    def test_home_prompt_only_describes_art(self):
        prompt = plans.compose_prompt("home", "wide", "layered", "A floating orchard",
                                      "Cool ink", "soft sky")
        self.assertNotRegex(prompt.lower(), r"clock|dock|icons?|screen|phone|wallpaper")
        self.assertIn("lower third", prompt)
        with self.assertRaises(ValueError):
            plans.compose_prompt("hero", "wide", "layered", "Space for app icons", "Ink", "haze")

    def test_rewording_two_recent_objects_still_counts_as_repeat(self):
        recent = [dict(motifs=["peg-hoofed cloth deer", "courtyard clothesline"])]
        plan = dict(source="original", motifs=["woven deer", "striped clotheslines"],
                    track="ink", subject="fawn", setting="garden", story="jump", composition="arc")
        with self.assertRaisesRegex(ValueError, "意象"):
            plans.validate_history(recent, "花园", "In Bloom", plan)
        plan["motifs"] = ["woven basket", "hanging clotheslines"]
        plans.validate_history(recent, "花园", "In Bloom", plan)

    def test_preview_ink_contrasts_with_date_and_time_background(self):
        for color in ("white", "black"):
            raw, preview = BytesIO(), BytesIO()
            Image.new("RGB", (864, 1536), color).save(raw, "PNG")
            render_lockscreen_preview(raw, preview, "")
            with Image.open(preview) as result:
                for y1, y2 in [(395, 459), (460, 720)]:
                    gray = result.crop((395, y1, 1110, y2)).convert("L")
                    lo, hi = gray.getextrema()
                    self.assertGreater(hi - lo, 150, color)

    @patch.dict(os.environ, CF_ACCOUNT_IDS="test", CF_API_TOKENS="test")
    @patch("requests.post")
    def test_visual_rejection_retries_without_counting_a_duplicate(self, post):
        from unittest.mock import Mock
        # 同一候选第二次通过审核，首次拒收不能占据套内去重名额。
        raw = BytesIO()
        Image.linear_gradient("L").resize((864, 1536)).save(raw, "PNG")
        image = Mock(status_code=200, headers={"Content-Type": "image/png"}, content=raw.getvalue())
        def verdict(label):
            response = Mock(status_code=200)
            response.json.return_value = {"success": True, "result": {"response": label}}
            return response

        denied = WallpaperBatch("OLED 暗黑极简")
        post.side_effect = [image, verdict("UI"), image, verdict("TEXT"), image, verdict("ANATOMY")]
        self.assertFalse(denied.generate("A bird", BytesIO()))
        self.assertEqual(post.call_count, 6)
        post.side_effect = [image, verdict("UI"), image, verdict("PASS")]
        with patch("requests.get", side_effect=OSError):
            self.assertTrue(WallpaperBatch("OLED 暗黑极简").generate("A bird", BytesIO()))
        self.assertEqual(post.call_count, 10)

    @patch("requests.post")
    def test_unknown_review_cannot_pass(self, post):
        from image_studio import review_artwork
        post.return_value.json.return_value = {"success": True, "result": {"response": "not PASS"}}
        with self.assertRaisesRegex(RuntimeError, "停止发布"):
            review_artwork(Image.new("RGB", (40, 60)), [("test", "test")])
