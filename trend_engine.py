import json
import os
import re
import tempfile
from difflib import SequenceMatcher
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

from creative_sources import resolve_source
from creative_tracks import CORE

load_dotenv(Path(__file__).with_name(".env"), override=True)
HISTORY_FILE = Path(__file__).with_name("history.json")

ROLES = {
    "hero": "封面主视觉", "minimal": "极简提炼", "shadow": "暗调层次",
    "light": "光线变化", "detail": "局部特写", "wide": "大尺度全景",
    "accent": "第二主色", "home": "低干扰桌面", "finale": "全新视角",
}

SCALES = ("wide", "medium", "close", "macro", "abstract")
LAYOUTS = (
    "centered", "diagonal", "layered", "frame-within-frame", "low-horizon",
    "high-horizon", "edge-led", "radial", "negative-space", "vertical-axis",
)
TRACKS = {track.name: track for track in CORE}

SYSTEM_PROMPT = """为一个全年龄手机壁纸系列创作九张图，输出单个 JSON 对象。
先根据来源提出三个不同的 concepts，每个包含 premise（英文画面设想）、style（词表键名）、
composition（英文视觉动线）。三个主风格和构图都不同。用 selected_concept（0 至 2）
选一个展开成整套，再自行写中文 theme_name 和英文 en_title，两种标题应表达同一主题。
标题应来自本次画面、动作或情境。美学词表只是视觉灵感，不是命名、主体或镜头模板。
节日来源请把一个真实的视觉母题融入新场景，避开贺卡、标语和模板化节庆图案。
自动续作（continuation）只延续 previous_work 中的原创系列。优先保留 identity；没有时从主体和世界提取辨识点。
保留辨识点，换一个事件、地点和镜头语言，避免重复此前故事，也不要引入第三方 IP。
自定义创意可能指定动漫、电影、剧集或已有作品，只有明确要求沿用已有 IP 或系列时才填写 ip_name。
可用历史作品线索或用户描述恢复身份。不熟悉的作品以用户给出的细节为准，不编造已知剧情或角色特征。
保留角色特征、世界观或视觉标识，设计新的场景、事件与构图，避免复刻已有海报、剧照和标志。
styles：从美学词表选择 1 至 2 个不同键名，主风格在前。有第二种时，用它补充材质或光线。
medium、subject、setting、palette、composition、story：简短英文，分别描述媒介、主体、环境、色板、总体构图和视觉故事。
audience：中文使用动机。anchor：约 12 个英文词，描述每张共享的媒介、色板和光线。
identity：原创、自动续作及已有 IP 续作必填。用简短英文描述共享且可见的角色或世界特征，让日后的续作可以沿用。自动续作如已有 identity，请原样返回。
shots：以九张分工的键名返回对象，每项有 scale、layout、scene。scale 和 layout 从给定列表选，
scene 用约 20 个英文词描述独立可见的镜头，明确焦点、视角或形态，避免仅更换色彩。
九张至少使用三种景别、五种布局，连续两张的布局不同。竖屏满版，顶部为锁屏时间留安静区域，
主要特征远离裁切边缘。home 镜头为桌面图标和底部 Dock 留低对比空间。系列色板与视觉叙事连贯。
en_description：一两句英文介绍画面和用途。tags：6 个不同英文搜索短语。
xhs_copy：中文笔记，含 emoji 标题、画面短句、5 个中文标签，省略交易话术。"""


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
    history.append({**creative, "title": title, "theme_name": theme_name, "en_title": en_title} if creative else title)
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


def _similar(left: str, right: str, threshold: float) -> bool:
    a, b = _key(left), _key(right)
    return bool(a and b and (a == b or (
        min(len(a), len(b)) >= 6 and SequenceMatcher(None, a, b).ratio() >= threshold
    )))


def _check_history(history, theme, title, creative):
    for entry in history:
        name = entry.get("title", "") if isinstance(entry, dict) else entry
        if not isinstance(name, str):
            continue
        zh, _, en = name.partition("(")
        if _similar(zh, theme, 0.86) or _similar(en, title, 0.86):
            raise ValueError(f"标题已使用：{name}，请重新构思")
    records = [item for item in history if isinstance(item, dict)]
    for entry in records[-24:]:
        same_subject = _similar(str(entry.get("subject", "")), creative["subject"], 0.82)
        same_setting = _similar(str(entry.get("setting", "")), creative["setting"], 0.82)
        same_story = _similar(str(entry.get("story", "")), creative["story"], 0.82)
        if same_subject and (same_setting or same_story):
            raise ValueError("主体与环境或叙事接近近期作品，请更换情境")
    for entry in records[-3:]:
        if entry.get("track") == creative["track"]:
            raise ValueError("主美学风格与最近三套重复，请切换主风格")
        if _similar(str(entry.get("composition", "")), creative["composition"], 0.85):
            raise ValueError("总体构图接近近期作品，请更换视觉动线")


def _validate_concepts(data, styles):
    concepts = data.get("concepts")
    selected = data.get("selected_concept")
    if not isinstance(concepts, list) or len(concepts) != 3 or type(selected) is not int or not 0 <= selected < 3:
        raise ValueError("请提出三个概念并用 0 至 2 选择一个")
    seen_styles = set()
    seen_premises = []
    seen_compositions = []
    normalized = []
    for concept in concepts:
        if not isinstance(concept, dict):
            raise ValueError("每条概念需包含 premise、style、composition")
        style, premise, composition = (_required(concept, field) for field in ("style", "premise", "composition"))
        if (style not in TRACKS or style in seen_styles or
                any(_similar(value, premise, 0.80) for value in seen_premises) or
                any(_similar(value, composition, 0.80) for value in seen_compositions)):
            raise ValueError("候选概念的主风格、故事设想和构图需要各自不同")
        seen_styles.add(style)
        seen_premises.append(premise)
        seen_compositions.append(composition)
        normalized.append({"premise": premise, "style": style, "composition": composition})
    if normalized[selected]["style"] != styles[0]:
        raise ValueError("选中概念与最终主风格不一致")
    return normalized, selected


def _build_plan(data, source, local_time, history):
    if not isinstance(data, dict) or not isinstance(data.get("shots"), dict):
        raise ValueError("必须输出包含 shots 对象的完整方案")
    shots = data["shots"]
    if shots.keys() != ROLES.keys():
        missing = sorted(ROLES.keys() - shots.keys())
        extra = sorted(shots.keys() - ROLES.keys())
        raise ValueError(f"shots 键名错误，缺少 {missing}，多出 {extra}")
    theme = _required(data, "theme_name")
    title = _required(data, "en_title")
    if not 2 <= len(theme) <= 22 or not re.search(r"[\u3400-\u9fff]", theme):
        raise ValueError("theme_name 需要包含中文，长度为 2 至 22 个字符")
    if not 2 <= len(title.split()) <= 9 or not re.search("[a-zA-Z]", title) or len(title) > 72:
        raise ValueError("en_title 需要 2 至 9 个英文词且不超过 72 个字符")
    ip_value = data.get("ip_name")
    ip_name = ip_value.strip() if isinstance(ip_value, str) and source["type"] == "brief" else ""
    if source.get("previous_work", {}).get("ip_name") and not ip_name:
        raise ValueError("延续已有 IP 时需要保留 ip_name")
    source_names = [*TRACKS, ip_name, source.get("name", ""), source.get("en_name", "")]
    if {_key(theme), _key(title)} & {_key(name) for name in source_names if name}:
        raise ValueError("请写作品专属标题，避免直接照用美学名、节日名或 IP 名")
    styles = data.get("styles")
    if (not isinstance(styles, list) or not 1 <= len(styles) <= 2 or
            not all(isinstance(style, str) and style in TRACKS for style in styles) or
            len(set(styles)) != len(styles)):
        raise ValueError("styles 必须选择 1 至 2 个不同的美学词表键名")
    track = TRACKS[styles[0]]
    concepts, selected = _validate_concepts(data, styles)
    creative = {
        "source": "ip" if ip_name else source["type"], "source_id": source.get("id"), "planned_at": local_time.isoformat(),
        "styles": styles, "track": track.name, "immersive": track.immersive,
    }
    for field in ("medium", "audience", "subject", "setting", "palette", "composition", "story"):
        creative[field] = _required(data, field)
    _check_history(history, theme, title, creative)

    tags = data.get("tags")
    if not isinstance(tags, list) or not all(isinstance(tag, str) and tag.strip() for tag in tags):
        raise ValueError("tags 必须是英文字符串列表")
    tags = list(dict.fromkeys(" ".join(tag.lower().split()) for tag in tags))
    if len(tags) != 6:
        raise ValueError(f"tags 去重后有 {len(tags)} 个，需 6 个不同的英文短语，当前为 {tags[:6]}")

    anchor = _required(data, "anchor")
    previous_work = source.get("previous_work", {})
    identity = ""
    if source["type"] == "continuation" and previous_work.get("identity"):
        identity = previous_work["identity"]
    elif source["type"] == "original" or ip_name or previous_work:
        identity = _required(data, "identity")
    if len(identity.split()) > 24:
        raise ValueError("identity 请压到 24 个英文词以内")
    prompts = []
    frames = []
    layouts = []
    scales = set()
    for role in ROLES:
        shot = shots[role]
        if not isinstance(shot, dict) or shot.get("scale") not in SCALES or shot.get("layout") not in LAYOUTS:
            raise ValueError(f"shots.{role} 需要包含有效的 scale、layout 与 scene")
        scene = _required(shot, "scene")
        if any(_similar(frame["scene"], scene, 0.8) for frame in frames):
            raise ValueError(f"shots.{role} 与其他画面过于相似，请改变焦点和视角")
        layout = shot["layout"]
        if layouts and layouts[-1] == layout:
            raise ValueError(f"shots.{role} 与上一张构图重复")
        if not re.search("[a-zA-Z]", scene) or len(f"{scene} {anchor}".split()) > 55:
            raise ValueError(f"shots.{role} 请使用英文，且 scene 与 anchor 合计不超过 55 词")
        layouts.append(layout)
        scales.add(shot["scale"])
        frames.append({"role": role, "scale": shot["scale"], "layout": layout, "scene": scene})
        identity_prompt = ""
        if identity:
            context = f" from {ip_name}" if ip_name else ""
            identity_prompt = f" Preserve the recurring identity{context}: {identity.rstrip('.')}."
        screen_prompt = " Soft contrast behind home-screen icons and near the bottom dock." if role == "home" else ""
        prompts.append(
            f"{shot['scale']} view, {layout} composition. {scene.rstrip('.')}. {anchor.rstrip('.')}. "
            f"Portrait wallpaper, full bleed, quiet clock area with {track.upper}. Keep key details inside crop-safe edges."
            f"{identity_prompt}{screen_prompt} No lettering."
        )
    if len(set(layouts)) < 5 or len(scales) < 3:
        raise ValueError("九张至少使用五种构图和三种景别")
    creative["layouts"] = layouts
    creative["scales"] = [frame["scale"] for frame in frames]
    if identity:
        creative["identity"] = identity
    if ip_name:
        creative["ip_name"] = ip_name
    return {
        "theme_name": theme,
        "en_title": title,
        "en_description": _required(data, "en_description"),
        "tags": tags,
        "prompts": prompts,
        "shots": frames,
        "concepts": concepts,
        "selected_concept": selected,
        "xhs_copy": _required(data, "xhs_copy"),
        "creative": creative,
    }


def discover_and_generate_plan(idea: str = "") -> dict:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        raise ValueError("未配置 LLM_API_KEY，请检查 .env 文件")

    base_url = os.getenv("LLM_BASE_URL", "").strip() or "https://api.deepseek.com"
    client = OpenAI(api_key=api_key, base_url=base_url)
    history = _load_history()
    local_time, source = resolve_source(history, idea)
    records = [item for item in history if isinstance(item, dict)]
    brief = {
        "当前时间": local_time.isoformat(),
        "创作来源": source,
        "美学词表": {
            track.name: {"媒介参考": track.media, "视觉线索": track.vision} for track in CORE
        },
        "九张分工": ROLES,
        "可选景别": SCALES,
        "可选布局": LAYOUTS,
        "避开这三个主风格": [item.get("track") for item in records[-3:]],
        "近期创作": [
            {field: item.get(field) for field in ("title", "subject", "setting", "story", "composition")}
            for item in records[-8:]
        ],
        "近期标题": [item if isinstance(item, str) else item.get("title", "")
                     for item in history[-12:] if isinstance(item, (dict, str))],
    }
    model = os.getenv("LLM_MODEL", "deepseek-chat").strip()
    for attempt in range(4):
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
            return _build_plan(json.loads(content), source, local_time, history)
        except ValueError as error:
            if attempt == 3:
                raise
            brief["上次校验失败"] = str(error)[:180]
