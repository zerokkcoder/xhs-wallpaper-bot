import json
import os
import re
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from creative_tracks import choose_direction

load_dotenv(Path(__file__).with_name(".env"), override=True)
HISTORY_FILE = Path(__file__).with_name("history.json")

ROLES = {
    "hero": "封面主视觉", "minimal": "极简提炼", "shadow": "暗调层次",
    "light": "光线变化", "detail": "局部特写", "wide": "大尺度全景",
    "accent": "第二主色", "home": "低干扰桌面", "finale": "全新视角",
}

SYSTEM_PROMPT = """为手机创作全年龄原创艺术壁纸，输出 JSON。先比较五种构想，选出缩小后仍醒目、能展开九幅作品的一种。
从视觉线索提取光色关系，自创场景与主体。让画面铺满竖屏，重心留在画内，上方安静。避免商品陈列。九张共用色彩语言，每张改变视角与形态，避免重复旧作。
theme_name：4至7个汉字。en_title：2至5个英文单词。audience：中文使用动机。
subject、setting、palette、composition：分别用简短英文描述主体、环境、色板、构图。
anchor：共用的媒介与光色，约15个英文词。shots：使用给定九个键，每项约25个英文词，只描述可见画面。
en_description：一两句英文介绍画面和用途。tags：6个不同英文搜索短语。
xhs_copy：中文字符串，含emoji标题、种草短句、下方闲置商品拍下秒发9张4K无水印原图引导、5个中文标签。
"""


def _load_history() -> list:
    path = Path(HISTORY_FILE)
    if not path.exists():
        return []
    history = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(history, list):
        raise ValueError("history.json 应为列表")
    return history


def record_generated_theme(theme_name: str, en_title: str, creative: dict | None = None):
    """九张生成成功后记录。兼容原有的双参数调用及字符串历史。"""
    history = _load_history()
    title = f"{theme_name} ({en_title})"
    history.append({"title": title, **creative} if creative else title)
    path = Path(HISTORY_FILE)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        temp_path.write_text(json.dumps(history[-300:], ensure_ascii=False, indent=2), encoding="utf-8")
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)


def _key(value: str) -> str:
    return re.sub(r"[\W_]+", "", value.casefold())


def _required(data: dict, field: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 必须是非空字符串")
    return value.strip()


def _check_history(history, theme, title, creative):
    for entry in history:
        name = entry.get("title", "") if isinstance(entry, dict) else entry
        zh, _, en = name.partition("(")
        if _key(zh) == _key(theme) or _key(en) == _key(title):
            raise ValueError(f"标题已使用：{name}，请重新构思")
        if isinstance(entry, dict) and all(
            _key(entry.get(field, "")) == _key(creative[field])
            for field in ("subject", "setting")
        ):
            raise ValueError(f"主体和环境已重复：{creative['subject']} / {creative['setting']}")


def _build_plan(data, track, medium, history):
    if not isinstance(data, dict) or not isinstance(data.get("shots"), dict):
        raise ValueError("必须输出包含 shots 对象的完整方案")
    theme = _required(data, "theme_name")
    title = _required(data, "en_title")
    creative = {"track": track.name, "medium": medium}
    for field in ("audience", "subject", "setting", "palette", "composition"):
        creative[field] = _required(data, field)
    _check_history(history, theme, title, creative)

    tags = data.get("tags")
    if not isinstance(tags, list) or not all(isinstance(tag, str) and tag.strip() for tag in tags):
        raise ValueError("tags 必须是英文字符串列表")
    tags = list(dict.fromkeys(tag.strip().lower() for tag in tags))
    if len(tags) != 6:
        raise ValueError("tags 必须有 6 个不同的英文搜索短语")

    anchor = _required(data, "anchor")
    prompts = []
    seen = set()
    for role in ROLES:
        shot = _required(data["shots"], role)
        if _key(shot) in seen:
            raise ValueError(f"{role} 画面描述与前面重复")
        seen.add(_key(shot))
        scene = f"{shot.rstrip('.')}. {anchor.rstrip('.')}"
        if len(scene.split()) > 55 or not re.search("[a-zA-Z]", shot):
            raise ValueError(f"{role} 请使用简洁英文，anchor 和单张描述合计不超过 55 词")
        prompts.append(
            f"{scene}. Full bleed, quiet upper third with {track.upper}. No lettering."
        )
    return {
        "theme_name": theme,
        "en_title": title,
        "en_description": _required(data, "en_description"),
        "tags": tags,
        "prompts": prompts,
        "xhs_copy": _required(data, "xhs_copy"),
        "creative": creative,
    }


def discover_and_generate_plan() -> dict:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        raise ValueError("未配置 LLM_API_KEY，请检查 .env 文件")

    client = OpenAI(api_key=api_key, base_url=os.getenv("LLM_BASE_URL", "https://deepseek.com").strip())
    history = _load_history()
    track, medium = choose_direction(history)
    brief = {
        "方向": track.name,
        "媒介": medium,
        "视觉线索": track.vision,
        "构图": "沉浸抽象，形态出画" if track.immersive else "全幅场景，焦点留在画内",
        "九张分工": ROLES,
        "近期同类": [
            f"{item.get('subject', '')[:80]} / {item.get('setting', '')[:80]}"
            for item in history if isinstance(item, dict) and item.get("track") == track.name
        ][-4:],
    }
    model = os.getenv("LLM_MODEL", "deepseek-chat").strip()
    for attempt in range(3):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(brief, ensure_ascii=False)},
        ]
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=1.0,
        )
        content = response.choices[0].message.content or ""
        try:
            return _build_plan(json.loads(content), track, medium, history)
        except ValueError as error:
            if attempt == 2:
                raise
            brief["上次校验失败"] = str(error)[:120]
