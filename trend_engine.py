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
    "hero": "封面主视觉，最鲜明的主题轮廓",
    "minimal": "日常极简，减少元素，保留主题识别点",
    "shadow": "暗部层次或低亮度版本",
    "light": "增强局部光感，OLED 仍以纯黑为主",
    "detail": "局部特写，展现独特纹理或笔触",
    "wide": "拉远或缩小图形，展示整体空间关系",
    "accent": "保持主体轮廓完整，以局部反射或材质对比引入第二主色，焦点靠近中轴",
    "home": "桌面版，中部也保持低细节和低对比",
    "finale": "收尾画面，以单一清晰轮廓和新的光线方向表达核心意象",
}

SYSTEM_PROMPT = """你为全球手机用户策划原创付费壁纸合集。输出一个 JSON 对象。
根据指定方向与媒介，构思一个具体使用场景和目标人群，为其设计一套可辨认的原创视觉系列。
避免重复历史中的主体、环境和构图组合，即使换色或改名也算重复。抽象题材用形态、层次关系代替实物和地点。
避免现成 IP、品牌标识、文字、数字、界面、人物正脸、手部特写和复杂人群。画面应适合全年龄用户。
先根据题材选择九种有辨识度的画面。抽象设计改变形态和色块关系，风景改变前中远景，静物改变姿态与光源。
主焦点在画面横向中央六成内，完整轮廓与左右边缘保持距离。顶部三分之一平静且偏暗，便于阅读白色时间。
hero 用清晰完整的主体建立系列风格。每张的主体形状或空间排列应有差异，避免连续多张相同的居中近景。
按媒介决定光照和背景，只有题材需要时才出现天空、地平线、雾气或体积光。

字段要求：
theme_name 为 4 至 7 个汉字，en_title 为 2 至 5 个英文单词，两者都要原创且简短。
audience 用一句中文描述具体用户和使用动机。
subject、setting、palette、composition 分别用简短英文概括核心主体、环境、2 至 4 个主色、标志性构图。
anchor 为 12 至 28 词英文短语，写明指定媒介、可见主体特征与共同色板，供九张图共用，不限定镜头和亮度。
shots 为对象，严格使用给定的九个英文键，每个值是 15 至 35 词的独立英文画面描述，接在 anchor 之后。
每张都写出具体可见的环境、构图、材质或光影变化，至少两个维度有区别。避免只换形容词或写用途。
anchor 和 shots 仅写画面，不写设备、用途、尺寸、禁令或角色键名。程序统一补充顶部布局、画幅和无文字约束。
en_description 用 1 至 2 句自然英文说明画面特色及不同版本的用途，不虚构实拍来源、设备认证或原生分辨率。
tags 为 6 个不同的英文搜索短语，覆盖具体主体、风格、配色和用途，避免无关系统版本和泛词堆砌。
xhs_copy 为中文字符串，含 emoji 标题、种草短句、下方闲置商品拍下秒发 9 张 4K 无水印原图的引导和 5 个中文标签。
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
        scene = f"{anchor}. {shot}"
        if len(scene.split()) > 75 or not re.search("[a-zA-Z]", shot):
            raise ValueError(f"{role} 请使用简洁英文，anchor 和单张描述合计不超过 75 词")
        prompts.append(
            f"{scene.rstrip('.')}. Vertical full bleed, clear focal shape in the middle or lower half, "
            "comfortably framed with open margins on both sides. "
            f"Quiet low-contrast upper third with {track.upper}. No text, numbers or logos."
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
    roles = ROLES.copy()
    if track.name in {"液态玻璃与光学折射", "高级三维材质", "OLED 暗黑极简"}:
        roles.update(
            detail="用一处连续曲面展示边缘与反射，控制亮部，避免密集碎点和成团气泡",
            finale="独立的完整形体与柔和投影形成呼应，用大块暗部衬托轮廓，控制零碎高光",
        )
    elif track.name in {"渐变与流体抽象", "包豪斯与现代几何设计"}:
        roles.update(detail="以两种色块交界的纹理为焦点", wide="舒展的大色面与少量几何形态")
    elif "风光" in track.name or "旅行" in track.name or "海洋" in track.name:
        roles.update(detail="以前景自然纹理引向远景", finale="换到俯视角度，以环境中的自然线条收尾")
    brief = {
        "方向": track.name,
        "媒介": medium,
        "顶部处理": track.upper,
        "九张分工": roles,
        "近期作品": history[-40:],
    }
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(brief, ensure_ascii=False)},
    ]
    for attempt in range(3):
        response = client.chat.completions.create(
            model=os.getenv("LLM_MODEL", "deepseek-chat").strip(),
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
            messages.append({"role": "assistant", "content": content})
            messages.append({"role": "user", "content": f"校验失败：{error}。请修正并重新输出完整 JSON。"})
