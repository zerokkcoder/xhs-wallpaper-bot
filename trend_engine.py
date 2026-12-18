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

SYSTEM_PROMPT = """创作缩略图醒目的全年龄原创手机壁纸。输出单个 JSON 对象，以下字段必填，除 shots 和 tags 外均为字符串。
从视觉线索提取光色，自创主体与环境，避开近期组合。竖屏满版，上方安静，避免商品陈列。九张共享色板，改变视角与形态。
theme_name：4至7个汉字。en_title：2至5个英文单词。audience：中文使用动机。
subject、setting、palette、composition：分别用简短英文描述主体、环境、色板、构图。
anchor：共用媒介与光色，约12个英文词。shots：对象，键与九张分工完全一致，值为约22词的英文字符串，只描述可见画面。
en_description：一两句英文介绍画面和用途。tags：6个不同英文搜索短语的数组。
xhs_copy：中文笔记，含emoji标题、画面短句、5个中文标签，省略交易话术。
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
            raise ValueError(f"请换一组意象，避开 subject={entry['subject'][:65]} 与 setting={entry['setting'][:65]} 的组合")


def _build_plan(data, track, medium, history):
    if not isinstance(data, dict) or not isinstance(data.get("shots"), dict):
        raise ValueError("必须输出包含 shots 对象的完整方案")
    shots = data["shots"]
    if shots.keys() != ROLES.keys():
        missing = sorted(ROLES.keys() - shots.keys())
        extra = sorted(shots.keys() - ROLES.keys())
        raise ValueError(f"shots 键名错误，缺少 {missing}，多出 {extra}")
    theme = _required(data, "theme_name")
    title = _required(data, "en_title")
    creative = {"track": track.name, "medium": medium}
    for field in ("audience", "subject", "setting", "palette", "composition"):
        creative[field] = _required(data, field)
    _check_history(history, theme, title, creative)

    tags = data.get("tags")
    if not isinstance(tags, list) or not all(isinstance(tag, str) and tag.strip() for tag in tags):
        raise ValueError("tags 必须是英文字符串列表")
    tags = list(dict.fromkeys(" ".join(tag.lower().split()) for tag in tags))
    if len(tags) != 6:
        raise ValueError(f"tags 去重后有 {len(tags)} 个，需 6 个不同的英文短语，当前为 {tags[:6]}")

    anchor = _required(data, "anchor")
    prompts = []
    seen = {}
    for role in ROLES:
        shot = _required(shots, role)
        key = _key(shot)
        if key in seen:
            raise ValueError(f"shots.{role} 与 shots.{seen[key]} 重复，请改变视角和形态")
        seen[key] = role
        scene = f"{shot.rstrip('.')}. {anchor.rstrip('.')}"
        if not re.search("[a-zA-Z]", shot):
            raise ValueError(f"shots.{role} 请使用英文")
        if len(scene.split()) > 55:
            raise ValueError(f"anchor {len(anchor.split())} 词，shots.{role} {len(shot.split())} 词，合计请压到 55 词以内")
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

    base_url = os.getenv("LLM_BASE_URL", "").strip() or "https://api.deepseek.com"
    client = OpenAI(api_key=api_key, base_url=base_url)
    history = _load_history()
    track, medium = choose_direction(history)
    brief = {
        "方向": track.name,
        "媒介": medium,
        "视觉线索": track.vision,
        "构图": "抽象形态延伸至画外，光色转折留在画内" if track.immersive else "全幅场景，主焦点留在画内",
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
            brief["上次校验失败"] = str(error)[:180]
