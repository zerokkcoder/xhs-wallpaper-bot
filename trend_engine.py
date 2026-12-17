import os
import json
import random
from datetime import datetime
from typing import Dict, Any, List
from openai import OpenAI
from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(_ENV_PATH, override=True)

HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "history.json")

# 面向全球海外收费壁纸站的 10 大高客单价宏观美学赛道（不限制具体物体，由模型自由发明创意）
GLOBAL_AESTHETIC_TRACKS = [
    "OLED 极致暗黑与微光流金美学（Deep pitch-black OLED luxury minimalism with subtle liquid gold, obsidian glass, and rim lighting）",
    "包豪斯与现代极简建筑光影（Minimalist brutalist architecture, warm terracotta concrete, dramatic geometric sunlight shadows, serene sky）",
    "超现实主义梦境与漂浮秘境（Surrealist poetic dreamscape, floating monoliths, mirror lakes, atmospheric fog, Rene Magritte meets modern digital art）",
    "深海与森林生物荧光奇观（Ethereal bioluminescent nature at twilight, glowing botanicals, deep teal and sapphire atmospheric depth）",
    "复古 70/80 年代模拟合成器与柯达胶片感（Nostalgic analog 35mm film grain aesthetic, warm Kodak Portra tones, retro coastal horizon, soft lens flare）",
    "侘寂风自然肌理与东方禅意留白（Wabi-sabi organic textures, weathered stone, misty mountain silhouettes, tranquil muted earth tones）",
    "液态玻璃与全息棱镜光学艺术（Translucent frosted glassmorphism, iridescent prism light refraction, soft pastel gradients, futuristic editorial art）",
    "印象派与野兽派高饱和厚涂油画（Vibrant expressive impasto oil painting, rich textured brushstrokes, sunlit botanical gardens and coastal cliffs）",
    "宇宙星云与极简科幻地平线（Minimalist sci-fi planetary horizon, colossal crescent planet in pastel twilight sky, lone traveler silhouette）",
    "北欧静谧冬日与极地冰川光影（Nordic arctic minimalism, glacier ice formations, soft pink polar dawn, calm reflective fjord waters）"
]

def _load_history() -> List[str]:
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
        except Exception:
            return []
    return []

def _save_history(history: List[str]):
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history[-300:], f, ensure_ascii=False, indent=2)

def record_generated_theme(theme_name: str, en_title: str):
    """仅在壁纸真正生成成功后记录主题，避免失败任务占用历史名额。"""
    history = _load_history()
    history.append(f"{theme_name} ({en_title})")
    _save_history(history)

def _normalize_copy(raw_copy: Any) -> str:
    if isinstance(raw_copy, str):
        return raw_copy.strip()
    if isinstance(raw_copy, dict):
        parts = []
        for v in raw_copy.values():
            parts.append(" ".join(str(x) for x in v) if isinstance(v, list) else str(v))
        return "\n\n".join(parts).strip()
    return str(raw_copy).strip()

def discover_and_generate_plan() -> Dict[str, Any]:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://deepseek.com").strip()
    model = os.getenv("LLM_MODEL", "deepseek-chat").strip()

    if not api_key:
        raise ValueError("未配置 LLM_API_KEY，请检查 .env 文件")

    client = OpenAI(api_key=api_key, base_url=base_url)
    history = _load_history()

    selected_track = random.choice(GLOBAL_AESTHETIC_TRACKS)
    random_seed = random.randint(10000, 99999)
    current_date = datetime.now().strftime("%Y-%m-%d")

    system_prompt = (
        "你是一位服务于全球顶尖数字艺术与独立付费壁纸站（面向欧美、日韩及全球 iOS 审美用户）的艺术总监兼 FLUX 提示词架构师。\n"
        "请根据给定的宏观美学赛道，**完全自由发挥创造力**，独立发明一个极具商业售卖价值、绝不落俗套的 9 张手机锁屏壁纸合集，并严格输出 JSON。\n\n"
        "【商业级 FLUX 提示词铁律（必须 100% 遵守）】\n"
        "1. 绝不出现死白背景与界面文字：严禁在英文提示词中出现 'lockscreen'、'clock'、'time'、'UI'、'empty space' 或 'negative space'（否则 AI 会把时间数字画进图里，或导致背景死白）。\n"
        "2. 顶部自然留白写法：统一通过描绘【上方三分之一为开阔柔和的渐变天空/深邃暗调夜空/淡薄云雾】实现自然留白，视觉主体放在画面中下部。\n"
        "3. 规避模型穿帮短板：严禁出现人物正脸、手部特写、复杂多人物。聚焦于自然奇观、建筑几何、抽象光影、静谧剪影与材质纹理。\n"
        "4. 全套 9 张必须围绕同一个原创核心主题与统一高级色板展开，通过切换不同景别、角度与光影层次形成完整的视觉叙事。\n\n"
        "5. 安全审核铁律：提示词必须使用纯净、客观的自然风景、建筑几何或光影色彩词汇，严禁出现任何可能触发内容审核误判的模糊词汇（如 intimate, bare, curves, flesh, blood, dark abyss 等）。\n\n"
        "【JSON 输出字段（同时兼顾国内小红书与海外独立站入库）】\n"
        "1. 'theme_name': 4~7个字的唯美中文主题名，严禁与历史主题重复。\n"
        "2. 'en_title': 2~5个英文单词的高级感英文系列标题（例如：'Obsidian Gold Horizon'、'Solitude in Terracotta'），用于海外壁纸站上架。\n"
        "3. 'en_description': 1~2句优雅的英文商品介绍（适合 Gumroad / 海外独立站展示）。\n"
        "4. 'tags': 包含 6 个英文 SEO 标签的列表（如 ['minimalist', 'oled', '4k', 'aesthetic', 'ios18', 'architecture']）。\n"
        "5. 'prompts': 包含 9 个英文提示词的列表，每个 50~75 词，必须包含细腻的材质、光影和色彩分级描述，并以 'expansive soft atmospheric sky in the upper third, main subject positioned in the lower half, vertical 9:16 composition, volumetric lighting, fine art aesthetic, pure artwork with no text and no numbers' 结尾。\n"
        "6. 'xhs_copy': 纯字符串格式的小红书爆款种草文案（含带Emoji吸睛标题 + 高级感短句 + 引导点击下方闲置商品拍下秒发9张4K无水印原图话术 + 5个中文标签）。"
    )

    user_prompt = (
        f"当前日期：{current_date} | 创意随机因子：#{random_seed}\n"
        f"本次宏观美学赛道方向：【{selected_track}】\n"
        f"注意：不要局限于常规套路，请在这个赛道下自由构思一个耳目一新的具体视觉意象！\n"
        f"历史已生成过的主题（严禁重复）：{', '.join(history[-40:]) if history else '无'}\n"
        "请立即输出完整 JSON。"
    )

    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        response_format={"type": "json_object"},
        temperature=1.0
    )

    plan = json.loads(resp.choices[0].message.content)
    theme_name = str(plan.get("theme_name", "极简光影壁纸")).strip()
    en_title = str(plan.get("en_title", "Aesthetic Horizon")).strip()
    en_description = str(plan.get("en_description", "Curated 4K mobile wallpaper collection.")).strip()
    tags = plan.get("tags", ["4k", "wallpaper", "minimalist"])
    prompts = plan.get("prompts", [])
    xhs_copy = _normalize_copy(plan.get("xhs_copy", ""))

    if not isinstance(prompts, list) or len(prompts) < 9:
        raise ValueError(f"提示词数量不足 9 条: {len(prompts)}")

    return {
        "theme_name": theme_name,
        "en_title": en_title,
        "en_description": en_description,
        "tags": tags,
        "prompts": prompts[:9],
        "xhs_copy": xhs_copy
    }
