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
fog mist cabin harvest festival pine field moss meadow desert rock canyon cliff coast boat pier dock lighthouse
road bridge skyline tower castle village cottage temple street alley window train car motorcycle
tiger wolf lion panda horse deer owl eagle fish whale turtle jellyfish shark dolphin
nebula astronaut comet eclipse sun cosmos orbit satellite mars
orchid lotus daisy tulip lavender petal meadow bamboo leaves maple rainbow fire lava
wave smoke geometry texture pattern line silk water sand stone reflection shadow firework
anime cartoon pixel sketch oil gothic cyberpunk silhouette drawing cityscape
""".split())
MOODS = set("dark light cute dreamy calm cozy pastel soft minimal minimalist oled aesthetic moody vibrant cinematic nocturnal night dusk dawn bright misty starry golden monochrome".split())
SLOTS = ("evergreen", "longtail", "seasonal")
VOCAB = SUBJECTS | MOODS | set(COLORS)
POOL = Path(__file__).with_name("keyword_pool.json")


def visual_words(text):
    words = []
    for token in re.findall(r"[a-z]+", text.lower()):
        if token not in VOCAB and token.endswith("s"):
            token = token[:-1]
        if token in VOCAB and token not in words:
            words.append(token)
    return words[:5]


def load_pool(today: date):
    try:
        data = json.loads(POOL.read_text("utf8"))
        if date.fromisoformat(data["created"]) <= today < date.fromisoformat(data["expires"]):
            if isinstance(data["topics"], list):
                return data["topics"]
    except (KeyError, OSError, TypeError, ValueError):
        pass
    return []


def demand(history, today):
    slot = os.getenv("WALLPAPER_SLOT")
    if slot not in SLOTS:
        return None
    recent = {tuple(sorted(item["source_id"].split())) for item in history[-35:]
              if isinstance(item,dict) and isinstance(item.get("source_id"),str)}
    day_words = set()
    for item in history[-35:]:
        if (isinstance(item, dict) and item.get("source") == "search"
                and str(item.get("planned_at", ""))[:10] == today.isoformat()):
            day_words.update(visual_words(str(item.get("source_id", ""))))
    for row in load_pool(today):
        if not isinstance(row,dict) or row.get("slot") != slot:
            continue
        topic = row.get("topic")
        if not isinstance(topic,str) or not re.fullmatch("[a-z ]{2,75}",topic):
            continue
        words = visual_words(topic)
        if not words or " ".join(words) != topic or tuple(sorted(words)) in recent:
            continue
        if day_words.intersection(words):
            continue
        return {"type":"search", "id":topic, "slot":slot,
                "subjects":[w for w in words if w in SUBJECTS],
                "colors":[w for w in words if w in COLORS],
                "mood":[w for w in words if w in MOODS]}
    return None
