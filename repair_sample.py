"""Backfill a missing sample from a local 4K original, without running checkout or generation."""
import argparse
import json
import os
import re
import tempfile
from pathlib import Path

import requests
from delivery_engine import _update_repo_catalog
from release_groups import GROUP, release_assets
from image_studio import export_sample


def repair(tag, original):
    if not re.fullmatch(r"pack-[0-9]{8}-[0-9]{6}", tag):
        raise ValueError("Invalid pack ID")
    repo, token = os.environ["GH_ASSET_REPO"], os.environ["GH_ASSET_TOKEN"]
    base = f"https://api.github.com/repos/{repo}"
    headers = {"Authorization": f"token {token}"}
    response = requests.get(f"{base}/contents/catalog.json",
                            headers={**headers, "Accept":"application/vnd.github.raw+json"}, timeout=30)
    response.raise_for_status()
    meta = next(item for item in response.json() if item["id"] == tag)
    if meta.get("sample_url"):
        return

    group = meta.get("release_tag", tag)
    if group != tag and not GROUP.fullmatch(group):
        raise ValueError("Invalid release group")
    response = requests.get(f"{base}/releases/tags/{group}", headers=headers, timeout=30)
    response.raise_for_status()
    release = response.json()
    existing = release_assets(f"{base}/releases", headers, release["id"])

    def upload(path, mime):
        if path.name in existing:
            return existing[path.name]["browser_download_url"]
        result = requests.post(release["upload_url"].split("{")[0], params={"name":path.name},
                               headers={**headers, "Content-Type":mime}, data=path.read_bytes(), timeout=60)
        result.raise_for_status()
        return result.json()["browser_download_url"]

    with tempfile.TemporaryDirectory() as directory:
        sample = Path(directory, f"{tag}_sample_1080.jpg")
        export_sample(original, sample)
        meta["sample_url"] = upload(sample, "image/jpeg")
        # Keep the original release manifest immutable and publish a revision.
        manifest = Path(directory, f"{tag}_metadata_v2.json")
        for field in ("zip_url", "original_zip_url", "preview_zip_url", "raw_urls"):
            meta.pop(field, None)
        manifest.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf8")
        upload(manifest, "application/json")
        _update_repo_catalog(token, repo, meta, sample_only=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack_id")
    parser.add_argument("original", type=Path)
    args = parser.parse_args()
    repair(args.pack_id, args.original)
