"""Reuse a numbered GitHub release for up to 50 packs, retaining immutable asset names."""
import re
import requests

GROUP = re.compile(r"wallpapers-([0-9]{4,8})")
PACK_LIMIT = 50
ASSET_LIMIT = 800


def release_assets(api, headers, release_id):
    assets = {}
    page = 1
    while True:
        response = requests.get(f"{api}/{release_id}/assets", headers=headers,
                                params={"per_page":100, "page":page}, timeout=30)
        response.raise_for_status()
        items = response.json()
        assets.update((item["name"], item) for item in items)
        if len(items) < 100:
            return assets
        page += 1


def select_release(api, headers, pack_id):
    # Find the most recent managed tag even when there are unrelated releases.
    response = requests.get(api, headers=headers, params={"per_page":10}, timeout=30)
    response.raise_for_status()
    number = max((int(match[1]) for item in response.json()
                  if (match := GROUP.fullmatch(item["tag_name"]))), default=1)
    while True:
        tag = f"wallpapers-{number:04d}"
        url = f"{api}/tags/{tag}"
        response = requests.get(url, headers=headers, timeout=30)
        if response.status_code == 404:
            response = requests.post(api, headers=headers, timeout=30, json={
                "tag_name":tag, "name":f"Pocket Fresco · {number:04d}",
                "body":"Phone wallpaper collections", "draft":False, "prerelease":False,
            })
            if response.status_code == 422:
                response = requests.get(url, headers=headers, timeout=30)
        response.raise_for_status()
        release = response.json()
        assets = release_assets(api, headers, release["id"])
        packs = sum(name.endswith("_4K_Pack.zip") for name in assets)
        if (any(name.startswith(pack_id + "_") for name in assets)
                or (packs < PACK_LIMIT and len(assets) + 16 <= ASSET_LIMIT)):
            return tag, release["upload_url"].split("{")[0], assets
        number += 1
