import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path
from trend_engine import discover_and_generate_plan, record_generated_theme
from image_studio import WallpaperBatch, render_lockscreen_preview, render_cover_grid
from delivery_engine import deliver_all

def _safe_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("_") or "wallpaper"

def main(*, plan_only: bool = False, idea: str = ""):
    if not plan_only:
        print("1. 正在结合历史作品策划本次壁纸系列...")
    plan = discover_and_generate_plan(idea)
    if plan_only:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    theme_name = plan["theme_name"]
    en_title = plan["en_title"]
    prompts = plan["prompts"]
    xhs_copy = plan["xhs_copy"]
    print(f"   今日锁定主题：【{theme_name}】")
    creative = plan.get("creative")
    if creative:
        print(f"   创作来源：{creative['source']} {creative.get('source_id') or ''}")
        print(f"   创作方向：{' + '.join(creative['styles'])} / {creative['medium']}，{creative['audience']}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    folder_name = f"{timestamp}_{_safe_filename(theme_name)}"
    output_dir = os.path.join("output", folder_name)
    raw_dir = os.path.join(output_dir, "raw")
    preview_dir = os.path.join(output_dir, "preview")
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(preview_dir, exist_ok=True)
    Path(output_dir, "creative_plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8",
    )

    copy_path = os.path.join(output_dir, "xhs_copy.txt")
    with open(copy_path, "w", encoding="utf-8") as f:
        f.write(xhs_copy)

    watermark = os.getenv("WATERMARK_TEXT", "@每日壁纸美学").strip()
    raw_paths = []
    preview_paths = []
    batch = WallpaperBatch((creative or {}).get("track", ""), preserve_identity=(creative or {}).get("source") in {"ip", "continuation"} or bool(idea and (creative or {}).get("identity")))

    print("2. 开始批量生成 9 张竖屏高清壁纸与锁屏样机图...")
    for idx, prompt in enumerate(prompts, 1):
        print(f"   正在生成第 {idx}/{len(prompts)} 张...")
        raw_path = os.path.join(raw_dir, f"wallpaper_{idx:02d}.jpg")
        preview_path = os.path.join(preview_dir, f"preview_{idx:02d}.webp")

        if not batch.generate(prompt, raw_path):
            raise RuntimeError(f"第 {idx} 张未能生成合格作品，本套停止发布")
        render_lockscreen_preview(raw_path, preview_path, watermark)
        raw_paths.append(raw_path)
        preview_paths.append(preview_path)

    if len(raw_paths) == 9:
        cover_path = os.path.join(preview_dir, "00_cover_grid.jpg")
        cover_en_path = os.path.join(preview_dir, "00_cover_grid_en.jpg")
        render_cover_grid(preview_paths, cover_path, theme_name)
        render_cover_grid(preview_paths, cover_en_path, theme_name, en_title=en_title)
        print(f"3. 中英文九宫格首图海报合成完毕: {cover_path} / {cover_en_path}")
        print(f"\n本地生成完成！输出目录：{output_dir}")
        published = deliver_all(output_dir, plan, raw_paths, preview_paths, cover_path, copy_path, cover_en_path)
        if creative and published and published.get("id"):
            creative["pack_id"] = published["id"]
        record_generated_theme(theme_name, en_title, creative)
    else:
        raise RuntimeError(f"本套仅有 {len(raw_paths)}/9 张，停止发布")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan-only", action="store_true", help="仅生成策划 JSON，无生图和发布")
    parser.add_argument("--idea", default="", help="用自然语言指定主题、风格或 IP")
    args = parser.parse_args()
    main(plan_only=args.plan_only, idea=args.idea)
