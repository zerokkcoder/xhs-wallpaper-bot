"""按手机预览比例检查原始候选图，并对入选作品做本地超分。"""

import hashlib
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import requests
from PIL import Image

MODEL_URL = "https://raw.githubusercontent.com/Saafke/FSRCNN_Tensorflow/6a4812c4ef1c4f5947d79beafa32a05a6eb4a94d/models/FSRCNN_x2.pb"
MODEL_SHA256 = "366b33f0084c7b3f2bf6724f0a2c77bca94fcec9d7b6d72389d330073b380d5c"
SIZE = (864, 1536)


def _margin(side):
    # A quiet outer band followed by an abrupt, nearly full-width transition.
    width = side.shape[1]
    strip = side[:len(side) // 8, width // 10:width * 9 // 10].astype(np.int16)
    paper = np.median(strip[:5], axis=(0, 1))
    delta = np.abs(strip - paper).max(axis=2)
    if np.percentile(delta[:5], 90) > 12:
        return 0
    jumps = (np.abs(strip[5:] - strip[:-5]).max(axis=2) > 25).mean(axis=1)
    hits = np.flatnonzero((jumps > .64) & ((delta[5:] > 25).mean(axis=1) > .64))
    if not hits.size:
        return 0
    start = int(hits[0]) + 5
    if np.percentile(delta[:max(1, start - 4)], 90) > 15:
        return 0
    return start + 10


def normalize_edges(image):
    """Remove narrow printed borders before fingerprinting, review and super-resolution."""
    if image.size != SIZE:
        return image, None
    pixels = np.asarray(image.convert("RGB"))
    columns = pixels.transpose(1, 0, 2)
    top, bottom, left, right = [_margin(side) for side in (pixels, pixels[::-1], columns, columns[::-1])]
    w, h = SIZE
    # A pale gutter enclosed by two dark rules signals multiple comic panels.
    gray = np.asarray(image.convert("L"))[:, w//10:-w//10]
    blank = (gray > 215).mean(axis=1) > .94
    dark = (gray < 150).mean(axis=1)
    transitions = np.diff(np.r_[0, blank, 0])
    for start, end in zip(np.flatnonzero(transitions == 1), np.flatnonzero(transitions == -1)):
        if (h * .1 < start < end < h * .9 and 5 <= end-start <= 70
                and dark[start-12:start].max() > .4 and dark[end:end+12].max() > .4):
            return image, "FRAME"
    if not any((left, right, top, bottom)):
        return image, None
    # Avoid cropping a natural horizon or a single architectural line.
    if not ((top and bottom) or (left and right)):
        return image, None
    scale = min((w-left-right)/w, (h-top-bottom)/h)
    if scale < .85:
        return image, "FRAME"
    x = (w + left - right - w*scale) / 2
    y = (h + top - bottom - h*scale) / 2
    return image.resize(SIZE, Image.Resampling.LANCZOS, box=(x, y, x+w*scale, y+h*scale)), None


def inspect_candidate(image, accepted, track):
    if image.size != SIZE:
        return f"画幅异常 {image.size}"
    thumb = image.convert("RGB").resize((288, 512))
    gray = np.asarray(thumb.convert("L"))
    if np.asarray(thumb).std(axis=(0, 1)).max() < 4:
        return "近乎纯色"

    # 手机样机会裁掉左右各约 9%，主要轮廓集中在单侧边缘时重绘。
    edges = cv2.Canny(gray, 40, 100) > 0
    count = edges.sum()
    if count > 150 and max(edges[:, :48].sum(), edges[:, -48:].sum()) > count * 0.5:
        return "焦点偏出窄屏"
    if track not in {"渐变与流体抽象", "OLED 暗黑极简"}:
        if cv2.Laplacian(gray, cv2.CV_32F).var() < 3 and gray.std() < 25:
            return "缺乏清晰轮廓"
    if track in {"液态玻璃与光学折射", "高级三维材质", "OLED 暗黑极简"}:
        # 暗底上集中出现大量微小高光，容易在放大时形成破碎的亮斑。
        highlights = edges & (gray > 150)
        density = highlights.reshape(8, 64, 6, 48).mean(axis=(1, 3))
        if gray.mean() < 50 and density.max() > 0.10 and highlights.sum() > count * 0.24:
            return "暗部高光过密"

    small = thumb.resize((36, 64))
    signature = np.asarray(small, dtype=np.float32)
    # 去掉大范围亮度变化，识别换色、换光后仍然重合的主要轮廓。
    luma = np.asarray(small.convert("L"), dtype=np.float32)
    contours = luma - cv2.GaussianBlur(luma, (0, 0), 3)
    contours = cv2.normalize(contours, None).ravel()
    for previous, previous_contours in accepted:
        if np.mean((signature - previous) ** 2) < 36 or contours @ previous_contours > 0.60:
            return "套内画面近似重复"
    accepted.append((signature, contours))
    return None


@lru_cache(maxsize=1)
def _upscaler():
    path = Path("output/FSRCNN_x2.pb")
    try:
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest() != MODEL_SHA256:
            response = requests.get(MODEL_URL, timeout=20)
            response.raise_for_status()
            if hashlib.sha256(response.content).hexdigest() != MODEL_SHA256:
                raise ValueError("超分模型校验失败")
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(response.content)
        model = cv2.dnn_superres.DnnSuperResImpl_create()
        model.readModel(str(path))
        model.setModel("fsrcnn", 2)
        return model
    except (OSError, ValueError, cv2.error) as error:
        print(f"[超分] {type(error).__name__}，本套使用 Lanczos 放大")
        return None


def enhance_to_4k(image: Image.Image) -> Image.Image:
    rgb = image.convert("RGB")
    model = _upscaler()
    if model is not None:
        try:
            bgr = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
            enlarged = model.upsample(bgr)
            rgb = Image.fromarray(cv2.cvtColor(enlarged, cv2.COLOR_BGR2RGB))
        except cv2.error:
            print("[超分] 推理失败，本张使用 Lanczos 放大")
    return rgb.resize((2160, 3840), Image.Resampling.LANCZOS)
