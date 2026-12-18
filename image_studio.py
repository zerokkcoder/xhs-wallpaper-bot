import os
import re
import base64
from io import BytesIO
from datetime import datetime
from typing import List
import requests
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(_ENV_PATH, override=True)


def _log(msg: str):
    """实时刷新标准输出，确保 GitHub Actions 能完整显示日志"""
    print(msg, flush=True)


def _mask_id(account_id: str) -> str:
    if len(account_id) <= 8:
        return account_id
    return f"{account_id[:4]}...{account_id[-4:]}"


def get_font(size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/System/Library/Fonts/PingFang.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/simhei.ttf"
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _text_w(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> int:
    b = draw.textbbox((0, 0), text, font=font)
    return b[2] - b[0]


def _enhance_to_4k(im: Image.Image) -> Image.Image:
    im = im.convert("RGB")
    w, h = im.size
    tw = int(h * (9 / 16))
    if tw <= w:
        left = (w - tw) // 2
        im = im.crop((left, 0, left + tw, h))
    else:
        th = int(w * (16 / 9))
        top = (h - th) // 2
        im = im.crop((0, top, w, top + th))
    im_4k = im.resize((2160, 3840), Image.Resampling.LANCZOS)
    return im_4k.filter(ImageFilter.UnsharpMask(radius=1.8, percent=115, threshold=3))


def _sanitize_prompt_for_cf(prompt: str) -> str:
    """按单词边界过滤易触发 Cloudflare 审核器误判的敏感/隐喻英文词汇"""
    risky_words = [
        "intimate", "sensual", "flesh", "naked", "nude", "bare", "skin",
        "curves", "curvy", "erotic", "seductive", "passion", "desire",
        "blood", "bleeding", "darkness", "abyss", "skull", "dead", "death"
    ]
    pattern = r"\b(" + "|".join(re.escape(w) for w in risky_words) + r")\b"
    cleaned = re.sub(pattern, "serene", prompt, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", cleaned).strip()


def generate_single_wallpaper(prompt: str, save_path: str) -> bool:
    # 支持多账号逗号分隔轮询，同时向下兼容单账号配置
    ids_raw = os.getenv("CF_ACCOUNT_IDS") or os.getenv("CF_ACCOUNT_ID") or ""
    tokens_raw = os.getenv("CF_API_TOKENS") or os.getenv("CF_API_TOKEN") or ""

    account_ids = [x.strip().strip('"').strip("'") for x in ids_raw.split(",") if x.strip()]
    api_tokens = [x.strip().strip('"').strip("'") for x in tokens_raw.split(",") if x.strip()]

    if not account_ids or len(account_ids) != len(api_tokens):
        _log(
            f"    [配置错误] Cloudflare 账号与 Token 数量不匹配或为空: "
            f"ids={len(account_ids)}, tokens={len(api_tokens)}, env_path={_ENV_PATH}"
        )
        return False

    _log(f"    [CF 配置检查] 已加载 {len(account_ids)} 个 Cloudflare 账号")

    host = "api.cloudflare.com"
    safe_base = _sanitize_prompt_for_cf(prompt[:400])
    attempts = [
        f"{safe_base}, soft atmospheric lighting, rich subtle color transitions, fine art digital illustration, full bleed edge-to-edge, pure artwork with zero text and zero numbers",
        "Serene minimalist pastel sky gradient over tranquil mountain lake horizon, soft twilight clouds, calm atmospheric lighting, fine art landscape wallpaper, pure scenery with no text"
    ]

    for acc_idx, (account_id, api_token) in enumerate(zip(account_ids, api_tokens)):
        acc_tag = f"账号 #{acc_idx + 1} ({_mask_id(account_id)})"
        url = f"https://{host}/client/v4/accounts/{account_id}/ai/run/@cf/black-forest-labs/flux-1-schnell"
        headers = {
            "Authorization": f"Bearer {api_token}",
            "Content-Type": "application/json",
        }

        for idx, final_prompt in enumerate(attempts):
            try:
                _log(f"    [请求生图] {acc_tag} | 尝试 #{idx + 1}")
                # FLUX.1-schnell 官方推荐 4 步，画质一致且每日免费额度翻倍
                resp = requests.post(
                    url,
                    json={"prompt": final_prompt, "steps": 4},
                    headers=headers,
                    timeout=90,
                )

                if resp.status_code == 200:
                    content_type = resp.headers.get("Content-Type", "")
                    if "image/" in content_type:
                        img_bytes = resp.content
                    else:
                        try:
                            data = resp.json()
                        except Exception as je:
                            _log(f"    [响应解析失败] {acc_tag} | 200 但 JSON 解析失败: {je} | 内容: {resp.text[:300]}")
                            continue
                        b64 = data.get("result", {}).get("image")
                        if not b64:
                            _log(f"    [响应无图] {acc_tag} | 200 但缺少 result.image | 内容: {resp.text[:300]}")
                            continue
                        img_bytes = base64.b64decode(b64)

                    with Image.open(BytesIO(img_bytes)) as im:
                        _enhance_to_4k(im).save(save_path, "JPEG", quality=98, subsampling=0)
                    _log(f"    [生图成功] {acc_tag} | 已保存至 {save_path}")
                    return True

                full_err = resp.text
                err_preview = full_err[:500]
                if resp.status_code == 429:
                    _log(f"    [HTTP 429 限流/额度] {acc_tag} | 完整响应: {full_err}")
                    _log(f"    [额度切换] {acc_tag} 不可用，尝试下一个账号...")
                    break

                _log(f"    [Cloudflare 异常] {acc_tag} | HTTP {resp.status_code} | 响应: {err_preview}")
                if resp.status_code == 400 and "NSFW" in full_err and idx == 0:
                    _log("    [自动恢复] 触发安全词误判，正在使用纯净风景提示词自动重试...")
                    continue
                break
            except Exception as e:
                _log(f"    [Cloudflare 请求异常] {acc_tag} | {type(e).__name__}: {e}")
                break

    _log("    [提示] 所有 Cloudflare 账号本次均未成功出图，请查看上方各账号的 HTTP 状态码与完整响应。")
    return False


def _draw_iphone_screen(raw_4k_path: str, watermark: str) -> Image.Image:
    sw, sh = 1179, 2556
    with Image.open(raw_4k_path) as raw_im:
        raw = raw_im.convert("RGBA")
    rw, rh = raw.size
    trw = int(rh * (sw / sh))
    left = max(0, (rw - trw) // 2)
    screen = raw.crop((left, 0, left + trw, rh)).resize((sw, sh), Image.Resampling.LANCZOS)

    # 预先生成底部按钮区域的局部高斯模糊底图，模拟 iOS 原生毛玻璃 (Liquid Glass) 质感
    blurred_bg = screen.filter(ImageFilter.GaussianBlur(radius=28))

    ov = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    # 顶部轻微暗角保护时钟清晰度
    for y in range(int(sh * 0.26)):
        d.line([(0, y), (sw, y)], fill=(0, 0, 0, int(70 * (1 - y / (sh * 0.26)))))

    # 顶部状态栏（信号格 + 5G + 电池）
    sb_y = 68
    for i in range(4):
        bh = 10 + i * 5
        bx = sw - 195 + i * 11
        d.rounded_rectangle([bx, sb_y + (25 - bh), bx + 7, sb_y + 25], radius=2, fill=(255, 255, 255, 235))
    d.text((sw - 142, sb_y - 2), "5G", font=get_font(26), fill=(255, 255, 255, 235))
    d.rounded_rectangle([sw - 92, sb_y + 3, sw - 42, sb_y + 25], radius=6, outline=(255, 255, 255, 220), width=3)
    d.rounded_rectangle([sw - 87, sb_y + 7, sw - 50, sb_y + 21], radius=3, fill=(255, 255, 255, 240))

    # 灵动岛
    di_w, di_h = 330, 96
    di_x, di_y = (sw - di_w) // 2, 36
    d.rounded_rectangle([di_x, di_y, di_x + di_w, di_y + di_h], radius=48, fill=(10, 10, 12, 255))
    cx, cy = di_x + di_w - 52, di_y + 48
    d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(22, 28, 42, 255))
    d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=(45, 75, 135, 180))

    # 日期与锁屏大时钟（英文日期与星期，适配海外站预览）
    weekdays_en = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    now = datetime.now()
    months_en = (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    )
    date_txt = f"{weekdays_en[now.weekday()]}, {months_en[now.month - 1]} {now.day}"
    df, tf = get_font(48), get_font(225)
    d.text(((sw - _text_w(d, date_txt, df)) / 2, 215), date_txt, font=df, fill=(255, 255, 255, 235))
    d.text(((sw - _text_w(d, "09:41", tf)) / 2, 275), "09:41", font=tf, fill=(255, 255, 255, 245))

    # 底部毛玻璃圆钮底图贴入（左右各一个直径 136px 的圆）
    br, by, lcx, rcx = 68, sh - 175, 165, sw - 165
    for btn_x in (lcx, rcx):
        box = (btn_x - br, by - br, btn_x + br, by + br)
        btn_mask = Image.new("L", (br * 2, br * 2), 0)
        ImageDraw.Draw(btn_mask).ellipse([0, 0, br * 2, br * 2], fill=255)
        screen.paste(blurred_bg.crop(box), box, btn_mask)
        # 毛玻璃暗色压底 + 玻璃边缘高光环
        d.ellipse(box, fill=(15, 15, 20, 105), outline=(255, 255, 255, 65), width=2)

    # 精细绘制左侧【手电筒】图标
    w_main = (255, 255, 255, 240)
    d.rounded_rectangle([lcx - 16, by - 30, lcx + 16, by - 24], radius=2, fill=w_main)
    d.polygon([(lcx - 16, by - 21), (lcx + 16, by - 21), (lcx + 9, by - 8), (lcx - 9, by - 8)], fill=w_main)
    d.rounded_rectangle([lcx - 9, by - 7, lcx + 9, by + 30], radius=4, fill=w_main)
    d.rounded_rectangle([lcx - 3, by + 2, lcx + 3, by + 13], radius=2, fill=(30, 30, 35, 210))

    # 精细绘制右侧【相机】图标
    d.polygon([(rcx - 11, by - 23), (rcx + 11, by - 23), (rcx + 15, by - 16), (rcx - 15, by - 16)], fill=w_main)
    d.rounded_rectangle([rcx - 28, by - 16, rcx + 28, by + 22], radius=8, fill=w_main)
    d.ellipse([rcx - 13, by - 10, rcx + 13, by + 16], fill=(35, 35, 40, 220))
    d.ellipse([rcx - 8, by - 5, rcx + 8, by + 11], fill=w_main)
    d.ellipse([rcx + 16, by - 11, rcx + 21, by - 6], fill=(35, 35, 40, 220))

    # 底部 Home 横条
    d.rounded_rectangle([(sw - 420) // 2, sh - 42, (sw + 420) // 2, sh - 28], radius=7, fill=(255, 255, 255, 235))

    if watermark:
        wf = get_font(38)
        d.text(((sw - _text_w(d, watermark, wf)) / 2, int(sh * 0.53)), watermark, font=wf, fill=(255, 255, 255, 115))

    return Image.alpha_composite(screen, ov)


def render_lockscreen_preview(raw_path: str, preview_path: str, watermark: str):
    scr = _draw_iphone_screen(raw_path, watermark)
    sw, sh = scr.size
    bezel, frame, px, py = 26, 18, 120, 140
    pw, ph = sw + (bezel + frame) * 2, sh + (bezel + frame) * 2
    cw, ch = pw + px * 2, ph + py * 2

    canvas = Image.new("RGBA", (cw, ch), (242, 240, 235, 255))
    shd = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    ImageDraw.Draw(shd).rounded_rectangle([px + 18, py + 38, px + pw + 18, py + ph + 38], radius=175, fill=(30, 28, 25, 85))
    canvas = Image.alpha_composite(canvas, shd.filter(ImageFilter.GaussianBlur(radius=42)))

    d = ImageDraw.Draw(canvas)
    bc = (188, 174, 156, 255)
    d.rounded_rectangle([px - 7, py + 460, px + 4, py + 540], radius=4, fill=bc)
    d.rounded_rectangle([px - 7, py + 610, px + 4, py + 760], radius=4, fill=bc)
    d.rounded_rectangle([px - 7, py + 800, px + 4, py + 950], radius=4, fill=bc)
    d.rounded_rectangle([px + pw - 4, py + 680, px + pw + 7, py + 910], radius=4, fill=bc)

    d.rounded_rectangle([px, py, px + pw, py + ph], radius=175, fill=(205, 192, 174, 255))
    d.rounded_rectangle([px + 3, py + 3, px + pw - 3, py + ph - 3], radius=172, outline=(238, 230, 218, 255), width=4)

    bx, by = px + frame, py + frame
    d.rounded_rectangle([bx, by, bx + sw + bezel * 2, by + sh + bezel * 2], radius=158, fill=(12, 12, 14, 255))

    mask = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, sw, sh], radius=134, fill=255)
    canvas.paste(scr, (bx + bezel, by + bezel), mask)
    canvas.convert("RGB").save(preview_path, "JPEG", quality=94)


def render_cover_grid(preview_paths: List[str], output_cover_path: str, theme_name: str, en_title: str = ""):
    if not preview_paths:
        return
    cw, ch = 1500, 2000
    canvas = Image.new("RGB", (cw, ch), (242, 240, 235))
    d = ImageDraw.Draw(canvas)
    tf, sf = get_font(68), get_font(34)
    if en_title:
        t_txt = en_title
        s_txt = "9 x 4K UHD Wallpapers | iPhone Lock Screen Ready"
    else:
        t_txt = f"今日壁纸｜{theme_name}"
        s_txt = "9张4K无水印原图合集 · iPhone锁屏已适配"
    d.text(((cw - _text_w(d, t_txt, tf)) / 2, 58), t_txt, font=tf, fill=(32, 30, 28))
    d.text(((cw - _text_w(d, s_txt, sf)) / 2, 146), s_txt, font=sf, fill=(115, 110, 104))

    cols, rows, mx, gx, gy, top = 3, 3, 65, 24, 20, 220
    with Image.open(preview_paths[0]) as sample:
        aspect = sample.width / sample.height

    cell_h = (ch - top - 50 - (rows - 1) * gy) // rows
    cell_w = int(cell_h * aspect)
    if cols * cell_w + (cols - 1) * gx > cw - 2 * mx:
        cell_w = (cw - 2 * mx - (cols - 1) * gx) // cols
        cell_h = int(cell_w / aspect)

    sx = (cw - (cols * cell_w + (cols - 1) * gx)) // 2
    for idx, p in enumerate(preview_paths[:9]):
        r, c = idx // cols, idx % cols
        with Image.open(p) as im:
            thumb = im.resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        canvas.paste(thumb, (sx + c * (cell_w + gx), top + r * (cell_h + gy)))

    canvas.save(output_cover_path, "JPEG", quality=96)


def render_dodo_product_image(cover_path: str, output_path: str):
    """Place the full cover on a square background for Dodo checkout."""
    with Image.open(cover_path) as source:
        cover = ImageOps.exif_transpose(source).convert("RGB")

    square = ImageOps.pad(
        cover, (1200, 1200), method=Image.Resampling.LANCZOS, color=cover.getpixel((0, 0))
    )
    square.save(output_path, "JPEG", quality=92, optimize=True)
