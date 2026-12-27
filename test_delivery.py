import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from zipfile import ZipFile

from PIL import Image
import delivery_engine as delivery
from image_studio import render_lockscreen_preview


class ReleaseTest(unittest.TestCase):
    @patch.object(delivery.requests, "put")
    @patch.object(delivery.requests, "get")
    def test_sample_patch(self, get, put):
        import base64
        import json
        rows = [{"id":"new","zip_url":"hidden"},{"id":"old","price":299}]
        get.return_value.json.return_value = {"encoding":"none","sha":"sha"}
        get.side_effect = [get.return_value, Mock(json=lambda: rows)]
        delivery._update_repo_catalog("token","repo",{"id":"old","sample_url":"ok"}, sample_only=True)
        updated = json.loads(base64.b64decode(put.call_args.kwargs["json"]["content"]))
        self.assertEqual(updated,[{"id":"new"},{"id":"old","price":299,"sample_url":"ok"}])

    @patch.object(delivery, "select_release", return_value=("wallpapers-0001","upload",{}))
    @patch.dict(os.environ, GH_ASSET_TOKEN="test", GH_ASSET_REPO="test/repo")
    @patch.object(delivery, "_update_repo_catalog")
    @patch.object(delivery, "publish_waffo_pack", return_value={"waffo_environment":"test", "waffo_product_id":"PROD_test"})
    @patch.object(delivery, "check_waffo_settings", return_value=299)
    @patch.object(delivery.requests, "post")
    def test_assets(self, post, settings, product, catalog, group):
        uploads = {}
        def upload(url, **kwargs):
            if "params" not in kwargs:
                return Mock(json=lambda: {"upload_url":"upload", "created_at":"today"})
            name = kwargs["params"]["name"]
            uploads[name] = kwargs["headers"]["Content-Type"]
            if fail and "sample" in name:
                raise delivery.requests.Timeout()
            return Mock(json=lambda: {"browser_download_url":name})
        post.side_effect = upload
        with tempfile.TemporaryDirectory() as folder:
            raw = Path(folder, "raw.jpg")
            preview = Path(folder, "preview.webp")
            Image.new("RGB", (2160,3840), "navy").save(raw)
            render_lockscreen_preview(raw, preview, "")
            with Image.open(preview) as image:
                self.assertEqual((image.format,image.size),("WEBP",(1507,2924)))
            args = (folder, "pack", {}, [raw]*9)
            with self.assertRaises(ValueError):
                delivery.sync_to_github_release(*args,[preview]*8,raw)
            post.assert_not_called()
            for fail in (False, True):
                delivery.sync_to_github_release(*args,[preview]*9,raw)
                meta = catalog.call_args.args[2]
                self.assertEqual(meta["release_tag"], "wallpapers-0001")
                self.assertEqual("sample_url" in meta, not fail)
                self.assertFalse(set(meta) & {"raw_urls","original_zip_url","preview_zip_url"})
                self.assertEqual(meta["preview_urls"],[f"pack_preview_{i:02d}.webp" for i in range(1,10)])
                self.assertTrue(all(uploads[name]=="image/webp" for name in meta["preview_urls"]))
                self.assertEqual(uploads["pack_sample_1080.jpg"],"image/jpeg")
                with Image.open(Path(folder,"pack_sample_1080.jpg")) as sample:
                    self.assertEqual((sample.format,sample.size),("JPEG",(1080,1920)))
            with ZipFile(Path(folder,"pack_4K_Pack.zip")) as archive:
                self.assertEqual(archive.namelist(),[f"4K_Wallpaper_{i:02d}.jpg" for i in range(1,10)])
            with ZipFile(Path(folder,"pack_Preview_Pack.zip")) as archive:
                self.assertEqual(archive.namelist()[1:],[f"Preview_{i:02d}.webp" for i in range(1,10)])
