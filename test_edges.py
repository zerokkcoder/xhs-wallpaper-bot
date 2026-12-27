import unittest
from PIL import Image, ImageDraw
from wallpaper_quality import normalize_edges, SIZE


class EdgeTests(unittest.TestCase):
    def test_frame(self):
        image = Image.new("RGB", SIZE, "ivory")
        draw = ImageDraw.Draw(image)
        draw.rectangle((40,56,824,1490), fill="teal", outline="black", width=4)
        result, reason = normalize_edges(image)
        self.assertFalse(reason)
        self.assertEqual(result.size, SIZE)
        self.assertEqual(result.getpixel((0,0)), (0,128,128))
        self.assertEqual(result.getpixel((863,1535)), (0,128,128))
        draw.rectangle((40,750,824,780),fill="ivory",outline="black",width=4)
        self.assertEqual(normalize_edges(image)[1],"FRAME")

    def test_large_frame_and_horizon(self):
        image = Image.new("RGB", SIZE, "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((80,130,784,1406),fill="green",outline="black",width=5)
        self.assertEqual(normalize_edges(image)[1],"FRAME")
        sky = Image.linear_gradient("L").resize(SIZE).convert("RGB")
        ImageDraw.Draw(sky).line((0,960,863,960),fill="black",width=4)
        self.assertIs(normalize_edges(sky)[0],sky)

    def test_horizontal_matte(self):
        image = Image.new("RGB",SIZE,"black")
        ImageDraw.Draw(image).rectangle((0,45,863,1490),fill="blue")
        result,reason=normalize_edges(image)
        self.assertIsNone(reason)
        self.assertEqual(result.getpixel((400,0)),(0,0,255))
