"""Prepare local Pin drafts for editorial selection. No Pinterest credentials or publishing."""
import argparse
import csv
import json
import re
from pathlib import Path
from urllib.parse import urlencode


def drafts(catalog):
    for item in catalog:
        pack = item["id"]
        if item.get("waffo_environment") not in ("prod","live_mode") or not item.get("waffo_product_id"):
            continue
        if not item.get("preview_urls") or not re.fullmatch(r"pack-[0-9]{8}-[0-9]{6}",pack):
            continue
        tracking = urlencode({"utm_source":"pinterest","utm_medium":"social","utm_content":pack})
        yield {
            "Title": (item["title_en"] + " | 4K Phone Wallpapers")[:100],
            "Media URL":item["preview_urls"][0],
            "Description":item.get("description_en","")[:500],
            "Link":f"https://wallpaper.starrudder.cc/packs/{pack}/?{tracking}",
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog",type=Path)
    args = parser.parse_args()
    output = Path("output/pinterest-drafts.csv")
    output.parent.mkdir(exist_ok=True)
    with output.open("w",encoding="utf-8-sig",newline="") as handle:
        writer = csv.DictWriter(handle,fieldnames=["Title","Media URL","Description","Link"])
        writer.writeheader()
        for row in drafts(json.loads(args.catalog.read_text("utf8"))):
            writer.writerow({key: "'" + val if val.lstrip().startswith(("=","+","-","@")) else val
                             for key,val in row.items()})
    print(output)
