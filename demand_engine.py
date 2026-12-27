"""Only controlled visual terms may cross from search data into a creative brief."""
import json
import os
import re
from datetime import date
from pathlib import Path

from seo_metadata import COLORS

SUBJECTS = set("""
mountain glacier ice cave forest lake ocean sunset sunrise moon star space galaxy planet sky
cloud rain snow winter autumn summer spring beach sea wave waterfall desert sand island palm
aurora northern lights flower rose blossom cherry botanical garden tree mushroom landscape
nature city street neon tokyo japan japanese architecture temple cat dog fox bear animal bird
butterfly dragon fantasy abstract gradient glass liquid geometric marble gold watercolor ink
painting illustration retro vintage floral leaf heart halloween christmas
""".split())
MOODS = set("dark light cute dreamy calm cozy pastel soft minimal minimalist oled aesthetic moody vibrant cinematic".split())
GENERIC = set("wallpaper wallpapers background backgrounds lockscreen lock screen phone mobile iphone android for hd 4k".split())
VOCAB = SUBJECTS | MOODS | set(COLORS)
POOL = Path(__file__).with_name("keyword_pool.json")


def terms(query):
    words = query.lower().split()
    if not set(words) & {"wallpaper", "wallpapers", "background", "backgrounds", "lockscreen"}:
        return []
    words = [word[:-1] if word.endswith("s") and word[:-1] in SUBJECTS else word for word in words]
    if set(words) - VOCAB - GENERIC:
        return []
    visual = list(dict.fromkeys(word for word in words if word in VOCAB))
    return visual if 1 <= len(visual) <= 5 and set(visual) != {"aesthetic"} else []


def load_pool(today: date):
    try:
        data = json.loads(POOL.read_text("utf8"))
        if date.fromisoformat(data["created"]) <= today <= date.fromisoformat(data["expires"]):
            if isinstance(data["topics"], list) and isinstance(data["series"], list):
                return data
    except (KeyError, OSError, TypeError, ValueError):
        pass
    return {}


def demand(history, today):
    slot = os.getenv("WALLPAPER_SLOT")
    if slot not in {"evergreen", "longtail"}:
        return None
    recent = {row.get("source_id") for row in history[-35:] if isinstance(row, dict)}
    for topic in load_pool(today).get("topics", []):
        if not isinstance(topic, str) or not re.fullmatch("[a-z ]{2,75}", topic):
            continue
        words = topic.split()
        if not 1 <= len(words) <= 5 or set(words) - VOCAB or topic in recent:
            continue
        if (len(words) >= 2) != (slot == "longtail"):
            continue
        return {"type": "search", "id": topic, "slot": slot,
                "subjects": [w for w in words if w in SUBJECTS],
                "colors": [w for w in words if w in COLORS],
                "mood": [w for w in words if w in MOODS]}
