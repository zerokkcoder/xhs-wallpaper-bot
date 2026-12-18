"""十个创作方向。每套只将选中的方向交给策划模型。"""

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Track:
    name: str
    media: tuple[str, ...]
    upper: str
    vision: str
    immersive: bool = False


# 十个常规方向提供可见的色彩、光线与空间关系，供策划模型延展。
CORE = [
    Track("OLED 暗黑极简", ("微光摄影", "光线追踪"), "deep black falloff",
          "黑曜石的暗面吞没边缘，一道熔金或冷蓝轮廓光沿起伏表面游走，黑色也参与构图", True),
    Track("极简建筑与空间光影", ("建筑摄影", "包豪斯空间设计"), "a serene sky or shaded wall",
          "暖赤陶与钴蓝天光在巨型庭院交汇，用锐利斜影和通向远处的门洞形成尺度感"),
    Track("超现实梦境", ("超现实摄影", "精细数字绘画"), "softly blended distant tones",
          "让一条自然规律发生诗意逆转，例如雾海上方倒悬的山谷，镜面水域中出现另一季节"),
    Track("深海与森林生物荧光", ("夜光自然插画", "电影环境绘景"), "deep teal haze",
          "暮色森林或深海峡谷中，蓝宝石色生物光沿有机脉络呼吸，前后景有冷暖层次"),
    Track("模拟胶片与旅行", ("35mm 彩色负片", "复古电影摄影"), "soft low-contrast grain",
          "复古合成器音乐氛围，七八十年代海岸公路的金色逆光，褪色青绿与琥珀色交错，用具体生活痕迹暗示故事"),
    Track("东方禅意与侘寂", ("水墨", "自然材质摄影", "木版画"), "muted tonal washes",
          "雨后石纹、松枝和层层退远的山影，以墨色浓淡和一抹暖色表现空气流动"),
    Track("液态玻璃与光学折射", ("光学摄影", "光线追踪渲染"), "diffused reflections",
          "透过连续弯曲的磨砂晶层看光谱分离，冰蓝和珊瑚粉沿宽阔弧面渐变，焦散穿透多层空间", True),
    Track("古典绘画与现代油画", ("印象派厚涂", "野兽派油画"), "broad quiet brushwork",
          "向阳花园或海崖，宽大可见的油彩笔触，用明黄与蓝紫色阴影表现风和阳光"),
    Track("宇宙与太空探索", ("天文摄影风格", "硬科幻概念设计"), "subtle deep-space tones",
          "巨型星体的弧线划过暮色天际，用细薄大气辉光与极小的地表遗迹呈现宇宙尺度"),
    Track("电影自然风光与极地", ("风光摄影", "电影静帧"), "soft distant atmosphere",
          "粉色极昼晨光穿过半透明的冰川，蓝色裂隙与峡湾倒影形成辽阔的远近关系"),
]

IMMERSIVE_TRACKS = {track.name for track in CORE if track.immersive}


def choose_direction(history: list) -> tuple[Track, str]:
    records = [item for item in history if isinstance(item, dict)]
    recent = {item.get("track") for item in records[-3:]}
    selected = random.choice([track for track in CORE if track.name not in recent])
    last_medium = next((item.get("medium") for item in reversed(records)
                        if item.get("track") == selected.name), None)
    media = [medium for medium in selected.media if medium != last_medium]
    return selected, random.choice(media)
