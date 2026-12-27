"""Derive public search facets from the accepted plan, without another LLM request."""
import re

CATEGORIES = {
    "dark": r"\b(dark|oled|midnight|nocturnal|night)\b|暗黑",
    "minimal": r"\b(minimal\w*|negative space)\b|极简|侘寂",
    "abstract": r"\b(abstract|geometric|optical|fluid|gradient)\b|抽象|液态玻璃",
    "nature": r"\b(glacier|forest|flower|mountain|landscape|ocean|wildlife|sea|nature|botanical)s?\b|风光|极地",
    "fantasy": r"\b(fantasy|surreal|magic|dreamscape|whimsical)\b|奇幻|梦境",
    "illustration": r"illustrat|gouache|watercolou?r|paint|ukiyo|gongbi|ink|sketch|插画|绘画",
}
COLORS = "black white grey gray cream red orange yellow green blue pink purple indigo violet cyan teal brown gold silver navy coral beige".split()


def metadata(plan):
    creative = plan.get("creative") or {}
    tags = plan.get("tags", [])
    text = " ".join([*tags, creative.get("track", ""), creative.get("medium", "")]).lower()
    category = next((name for name, pattern in CATEGORIES.items() if re.search(pattern, text)), None)
    palette = set(re.findall("[a-z]+", str(creative.get("palette", "")).lower()))
    subjects = [s.strip().lower() for s in creative.get("motifs", []) if isinstance(s, str) and s.strip()]
    keyword = next((tag for tag in tags if "wallpaper" in tag.lower()), None)
    if not keyword:
        keyword = f"{subjects[0] if subjects else plan.get('en_title', '')} phone wallpaper".strip()
    return {"category": category, "subjects": subjects, "colors": [
        color for color in COLORS if color in palette], "primary_keyword": keyword.lower()}
