"""Resolve the current creative source before asking the planning model."""

import os
from demand_engine import demand, load_pool
from datetime import date, datetime
from zoneinfo import ZoneInfo

from lunardate import LunarDate


# Lead time and aftermath are shared across holidays so a daily run can prepare ahead.
HOLIDAY_LEAD_DAYS = 7
HOLIDAY_AFTER_DAYS = 1
SOLAR_HOLIDAYS = (
    ("new-year", 1, 1, "元旦", "New Year"),
    ("valentines", 2, 14, "情人节", "Valentine's Day"),
    ("national-day-cn", 10, 1, "国庆节", "China National Day"),
    ("halloween", 10, 31, "万圣节", "Halloween"),
    ("christmas", 12, 25, "圣诞节", "Christmas"),
)
LUNAR_HOLIDAYS = (
    ("spring-festival", 1, 1, "春节", "Lunar New Year"),
    ("lantern-festival", 1, 15, "元宵节", "Lantern Festival"),
    ("dragon-boat", 5, 5, "端午节", "Dragon Boat Festival"),
    ("qixi", 7, 7, "七夕", "Qixi Festival"),
    ("mid-autumn", 8, 15, "中秋节", "Mid-Autumn Festival"),
)


def _nearby_holidays(today: date) -> list[dict]:
    results = []
    for year in range(today.year - 1, today.year + 2):
        for events, lunar in ((SOLAR_HOLIDAYS, False), (LUNAR_HOLIDAYS, True)):
            for slug, month, day, name, en_name in events:
                when = LunarDate(year, month, day).toSolarDate() if lunar else date(year, month, day)
                offset = (when - today).days
                if -HOLIDAY_AFTER_DAYS <= offset <= HOLIDAY_LEAD_DAYS:
                    results.append({
                        "type": "holiday", "id": f"{slug}-{year}", "name": name,
                        "en_name": en_name, "date": when.isoformat(), "days_until": offset,
                    })
    return sorted(results, key=lambda event: (abs(event["days_until"]), event["days_until"] < 0, event["id"]))


def _matches_work(item: dict, idea: str) -> bool:
    title = item.get("title", "")
    zh, _, en = title.partition("(") if isinstance(title, str) else ("", "", "")
    names = (item.get("ip_name"), item.get("theme_name"), item.get("en_title"), zh.strip(), en.rstrip(")").strip())
    return any(isinstance(name, str) and name and name.casefold() in idea.casefold() for name in names)


def _automatic_continuation(history: list, ranked=()) -> dict | None:
    # Leave at least three other completed packs between automatic continuations.
    if len(history) < 3 or any(
        isinstance(item, dict) and item.get("source") == "continuation" for item in history[-3:]
    ):
        return None
    records = [item for item in history if isinstance(item, dict)]
    used = {item.get("source_id") for item in records if item.get("source") == "continuation"}
    candidates = {item.get("pack_id"): item for item in history[:-3] if isinstance(item, dict)}
    preferred = [candidates[key] for key in ranked if isinstance(key, str) and key in candidates]
    for item in [*preferred, *reversed(history[-12:-3])]:
        if not isinstance(item, dict):
            continue
        if (item.get("source") not in {"original", "search"} or item.get("ip_name") or
                not all(isinstance(item.get(field), str) and item[field].strip()
                        for field in ("title", "subject", "setting")) or item["title"] in used):
            continue
        previous = {
            field: item[field] for field in ("title", "identity", "subject", "setting", "story")
            if item.get(field)
        }
        return {"type": "continuation", "id": item["title"], "previous_work": previous}
    return None


def resolve_source(history: list, idea: str = "", *, now: datetime | None = None) -> tuple[datetime, dict]:
    timezone = ZoneInfo("Asia/Shanghai")
    local = now.astimezone(timezone) if now is not None else datetime.now(timezone)
    if idea := idea.strip():
        reference = next((
            item for item in reversed(history)
            if isinstance(item, dict) and _matches_work(item, idea)
        ), None)
        source = {"type": "brief", "idea": idea}
        if reference:
            source["previous_work"] = {
                field: reference[field] for field in ("title", "ip_name", "identity", "subject", "setting", "story")
                if reference.get(field)
            }
        return local, source

    if topic := demand(history, local.date()):
        return local, topic
    slot = os.getenv("WALLPAPER_SLOT")
    if slot == "original":
        return local, {"type":"original"}
    if slot == "series":
        ranked = load_pool(local.date()).get("series", [])
        return local, _automatic_continuation(history, ranked) or {"type":"original"}

    recent_holidays = {
        item.get("source_id") for item in history if isinstance(item, dict) and item.get("source") == "holiday"
    }
    for event in _nearby_holidays(local.date()):
        if event["id"] not in recent_holidays:
            return local, event
    if slot == "seasonal":
        return local, {"type":"original"}
    return local, _automatic_continuation(history) or {"type": "original"}
