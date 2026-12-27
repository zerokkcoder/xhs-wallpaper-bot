import unittest

from seo_metadata import metadata


class GrowthTests(unittest.TestCase):
    def test_metadata(self):
        result = metadata({"tags":["pink glacier wallpaper"], "creative":{
            "palette":"pink, blue", "motifs":["Ice cave"]}})
        self.assertEqual(result, {"category":"nature","primary_keyword":"pink glacier wallpaper",
                                  "colors":["blue","pink"],"subjects":["ice cave"]})
        self.assertIsNone(metadata({})["category"])
