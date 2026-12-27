"""Public metadata only. Never download artwork or pass raw pages to the planner."""
import re
import time
from collections import Counter, defaultdict
from datetime import timedelta
from html.parser import HTMLParser

import requests

from demand_engine import visual_words


class Captions(HTMLParser):
    def __init__(self):
        super().__init__()
        self.items = []

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            alt = dict(attrs).get("alt") or ""
            if 3 <= len(alt) <= 200 and "wallpaper" in alt.lower():
                self.items.append(alt)


def signals(today):
    # English-language markets rotate. Suggestions are hints, not volume estimates.
    week = today.isocalendar().week
    markets = ("en-US", "en-GB", "en-CA", "en-AU")
    seeds = ["dark", "pink", "blue", "cute", "minimal", "nature", "aesthetic",
             "black", "purple", "forest", "ocean", "space", "anime", "vintage"]
    session = requests.Session()
    session.headers.update({"User-Agent": "PocketFresco/1.0 (+https://wallpaper.starrudder.cc/)"})
    with session:
        for index, seed in enumerate(seeds):
            market = markets[(week + index) % len(markets)]
            query = seed + " iphone wallpaper"
            try:
                response = session.get("https://api.bing.com/osjson.aspx",
                                       params={"query":query,"market":market}, timeout=8)
                response.raise_for_status()
                rows = response.json()[1]
                if isinstance(rows, list):
                    for row in rows[:12]:
                        if (isinstance(row, str) and "wallpaper" in row.lower()
                                and row.lower() != query and len(row) <= 100):
                            yield "bing/" + market, row
            except (requests.RequestException, ValueError, IndexError, TypeError, KeyError) as exc:
                print("Bing", market, type(exc).__name__)
                if response_status(exc) in (403, 429):
                    break
            time.sleep(.6)

        pages = {"wallpapers.com/iphone":"https://wallpapers.com/iphone"}
        for category in ("nature", "abstract", "city", "space", "animals"):
            pages["wallpaperscraft/" + category] = f"https://wallpaperscraft.com/catalog/{category}/downloads"
        for source, url in pages.items():
            time.sleep(1.1)
            try:
                response = session.get(url, timeout=12)
                response.raise_for_status()
                captions = Captions()
                captions.feed(response.text)
                for caption in captions.items[:60]:
                    yield source, caption
            except requests.RequestException as exc:
                print(source, type(exc).__name__)
                if source.startswith("wallpaperscraft/") and response_status(exc) in (403,429):
                    break


def response_status(exc):
    return getattr(getattr(exc, "response", None), "status_code", None)


# Include both hemispheres. These are calendar hypotheses, not measured popularity.
SEASONS = (
    ("winter snow", "winter aurora", "winter ice", "winter mist", "winter cabin"),
    ("spring blossom", "spring garden", "spring rain", "spring meadow", "spring butterfly"),
    ("summer beach", "summer sunset", "summer island", "summer lake", "summer festival"),
    ("autumn leaf", "autumn maple", "autumn fog", "autumn harvest", "autumn rain"),
)


def candidates(rows, today):
    evidence = defaultdict(Counter)
    seen = set()
    for source, caption in rows:
        words = visual_words(caption)
        key = (source, tuple(words))
        if not words or key in seen:
            continue
        seen.add(key)
        for word in words:
            evidence[word][source] += 1
        if len(words) > 1:
            evidence[" ".join(words[:4])][source] += 1
    if not evidence:
        raise ValueError("No usable public signals. Previous pool retained.")
    choices = []

    def add(slot, topic, sources):
        choices.append({"slot":slot, "topic":topic, "signals":dict(sources)})
    ranked = sorted(evidence, key=lambda name: (len(evidence[name]),sum(evidence[name].values())), reverse=True)
    for multi, slot in ((False, "evergreen"), (True, "longtail")):
        for name in [name for name in ranked if (" " in name) == multi][:65]:
            add(slot, name, evidence[name])
    season = ((today + timedelta(days=10)).month % 12) // 3
    for idx in (season, (season + 2) % 4):
        for index, basis in enumerate(SEASONS[idx]):
            compatible = [name for name in ranked if " " not in name and name not in basis.split()]
            if not compatible:
                continue
            for term in compatible[index::5][:4]:
                choices.append({"slot":"seasonal", "topic":f"{basis} {term}",
                                "observed":term, "signals":dict(evidence[term])})
    return choices
