import os
import re
from datetime import datetime
from trend_engine import discover_and_generate_plan, record_generated_theme
from image_studio import WallpaperBatch, render_lockscreen_preview, render_cover_grid
from delivery_engine import deliver_all

def _safe_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("_") or "wallpaper"

def main():
    print("1. 正在结合历史作品策划本次壁纸系列...")
    plan = discover_and_generate_plan()
    theme_name = plan["theme_name"]
    en_title = plan["en_title"]
    prompts = plan["prompts"]
    xhs_copy = plan["xhs_copy"]
    print(f"   今日锁定主题：【{theme_name}】")
    creative = plan.get("creative")
    if creative:
        print(f"   创作方向：{creative['track']} / {creative['medium']}，{creative['audience']}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    folder_name = f"{timestamp}_{_safe_filename(theme_name)}"
    output_dir = os.path.join("output", folder_name)
    raw_dir = os.path.join(output_dir, "raw")
    preview_dir = os.path.join(output_dir, "preview")
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(preview_dir, exist_ok=True)

    copy_path = os.path.join(output_dir, "xhs_copy.txt")
    with open(copy_path, "w", encoding="utf-8") as f:
        f.write(xhs_copy)

    watermark = os.getenv("WATERMARK_TEXT", "@每日壁纸美学").strip()
    raw_paths = []
    preview_paths = []
    batch = WallpaperBatch((creative or {}).get("track", ""))

    print("2. 开始批量生成 9 张竖屏高清壁纸与锁屏样机图...")
    for idx, prompt in enumerate(prompts, 1):
        print(f"   正在生成第 {idx}/{len(prompts)} 张...")
        raw_path = os.path.join(raw_dir, f"wallpaper_{idx:02d}.jpg")
        preview_path = os.path.join(preview_dir, f"preview_{idx:02d}.jpg")

        if not batch.generate(prompt, raw_path):
            raise RuntimeError(f"第 {idx} 张未能生成合格作品，本套停止发布")
        render_lockscreen_preview(raw_path, preview_path, watermark)
        raw_paths.append(raw_path)
        preview_paths.append(preview_path)

    if len(raw_paths) == 9:
        record_generated_theme(theme_name, en_title, creative)
        cover_path = os.path.join(preview_dir, "00_cover_grid.jpg")
        cover_en_path = os.path.join(preview_dir, "00_cover_grid_en.jpg")
        render_cover_grid(preview_paths, cover_path, theme_name)
        render_cover_grid(preview_paths, cover_en_path, theme_name, en_title=en_title)
        print(f"3. 中英文九宫格首图海报合成完毕: {cover_path} / {cover_en_path}")
        print(f"\n本地生成完成！输出目录：{output_dir}")
        deliver_all(output_dir, plan, raw_paths, preview_paths, cover_path, copy_path, cover_en_path)
    else:
        raise RuntimeError(f"本套仅有 {len(raw_paths)}/9 张，停止发布")


if __name__ == "__main__":
    main()
