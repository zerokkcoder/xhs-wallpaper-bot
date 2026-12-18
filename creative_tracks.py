"""创作方向、适用媒介和锁屏顶部处理。权重用于分配整组的选题机会。"""

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Track:
    name: str
    media: tuple[str, ...]
    upper: str


GROUPS = [
    (15, [
        Track("OLED 暗黑极简", ("微光摄影", "极简矢量", "材质渲染"), "deep black falloff"),
        Track("高级三维材质", ("产品级微距渲染", "雕塑静物摄影"), "smooth tonal shading"),
    ]),
    (15, [
        Track("液态玻璃与光学折射", ("光学摄影", "光线追踪渲染"), "diffused reflections"),
    ]),
    (10, [
        Track("渐变与流体抽象", ("网格渐变", "流体颜料", "柔焦光绘"), "a continuous tonal gradient"),
        Track("工业设计与机械", ("工业微距摄影", "精密三维建模"), "subdued surface reflections"),
        Track("包豪斯与现代几何设计", ("平面色块构成", "建筑摄影", "纸雕"), "a broad uninterrupted color plane"),
    ]),
    (10, [
        Track("超现实梦境", ("超现实摄影", "拼贴", "精细绘画"), "softly blended distant tones"),
    ]),
    (10, [
        Track("东方禅意与侘寂", ("水墨", "木版画", "自然材质摄影"), "muted tonal washes"),
        Track("极简建筑与空间光影", ("建筑摄影", "建筑模型渲染"), "unbroken indirect light"),
    ]),
    (10, [
        Track("电影自然风光与极地", ("宽容度风光摄影", "电影静帧"), "soft distant atmosphere"),
        Track("海洋与热带度假", ("水下摄影", "海岸航拍", "旅行海报"), "smooth ambient color"),
        Track("植物与微距自然", ("微距摄影", "植物学插画"), "a subdued tonal backdrop"),
        Track("模拟胶片与旅行", ("彩色负片摄影", "黑白纪实摄影"), "soft low-contrast grain"),
        Track("城市夜景与街头", ("长曝光摄影", "夜间胶片摄影"), "muted night tones"),
    ]),
    (10, [
        Track("温馨室内与慢生活", ("室内摄影", "手绘水彩"), "soft indirect illumination"),
        Track("田园浪漫与复古植物", ("复古版画", "刺绣", "水彩"), "a lightly textured color field"),
        Track("柔和梦幻与浪漫装饰", ("柔焦静物摄影", "粉彩插画"), "a soft pastel wash"),
    ]),
    (10, [
        Track("宇宙与太空探索", ("天文摄影风格", "硬科幻概念设计"), "subtle deep-space tones"),
        Track("史诗奇幻与生物荧光", ("奇幻环境原画", "夜光自然插画"), "subtle atmospheric depth"),
        Track("赛博朋克与复古未来", ("合成波海报", "电影概念设计"), "diffused neon falloff"),
    ]),
    (5, [
        Track("古典绘画与现代油画", ("厚涂油画", "印象派油画", "蛋彩画"), "broad quiet brushwork"),
        Track("原创治愈插画与可爱角色", ("彩铅", "平涂插画", "毛毡手作"), "a simple soft color field"),
    ]),
    (5, [
        Track("暗黑学院与哥特浪漫", ("古典静物摄影", "铜版画"), "soft shadow gradients"),
        Track("汽车与赛车文化", ("汽车摄影", "丝网印刷海报"), "a clean tonal backdrop"),
        Track("原创动漫与像素艺术", ("赛璐璐动画背景", "像素画"), "large simple color shapes"),
    ]),
]


def choose_direction(history: list) -> tuple[Track, str]:
    records = [item for item in history if isinstance(item, dict)]
    recent = {item.get("track") for item in records[-3:]}
    tracks, weights = [], []
    for weight, group in GROUPS:
        for track in group:
            if track.name not in recent:
                tracks.append(track)
                weights.append(weight / len(group))
    selected = random.choices(tracks, weights=weights, k=1)[0]
    last_medium = next((item.get("medium") for item in reversed(records)
                        if item.get("track") == selected.name), None)
    media = [medium for medium in selected.media if medium != last_medium]
    return selected, random.choice(media)
