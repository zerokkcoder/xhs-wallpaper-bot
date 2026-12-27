import unittest
from unittest.mock import patch, Mock

from release_groups import select_release, release_assets


def response(data, status=200):
    return Mock(status_code=status,json=lambda:data)


class Groups(unittest.TestCase):
    @patch("release_groups.requests.post")
    @patch("release_groups.requests.get")
    def test_reuse(self,get,post):
        get.side_effect=[response([{"tag_name":"wallpapers-0002"}]),
                         response({"id":1,"upload_url":"upload{?name}"}),response([])]
        self.assertEqual(select_release("api",{},"pack"),("wallpapers-0002","upload",{}))
        post.assert_not_called()

    @patch("release_groups.requests.post")
    @patch("release_groups.requests.get")
    def test_rotate(self,get,post):
        get.side_effect=[response([]),response({"id":1,"upload_url":"a"}),
                         response([{"name":f"{i}_4K_Pack.zip"} for i in range(50)]),
                         response({},404),response([])]
        post.return_value=response({"id":2,"upload_url":"b"})
        self.assertEqual(select_release("api",{},"pack"),("wallpapers-0002","b",{}))
        self.assertEqual(post.call_args.kwargs["json"]["tag_name"],"wallpapers-0002")

    @patch("release_groups.requests.get")
    def test_pagination(self,get):
        get.side_effect=[response([{"name":str(i)} for i in range(100)]),response([{"name":"last"}])]
        self.assertEqual(len(release_assets("api",{},1)),101)
