import os
from datetime import datetime
from dotenv import load_dotenv
from trend_engine import discover_and_generate_plan
from image_studio import generate_single_wallpaper, render_lockscreen_preview, render_cover_grid

load_dotenv()


def main():
    watermark = os.getenv("WATERMARK_TEXT", "@壁纸灵感社")
    today_tag = datetime.now().strftime("%Y%m%d_%H%M")

    print("1. 正在分析审美趋势并发掘今日爆款主题...")
    plan = discover_and_generate_plan()
    theme_name = plan["theme_name"]
    prompts = plan["prompts"]
    xhs_copy = plan["xhs_copy"]

    print(f"   今日锁定主题：【{theme_name}】")

    # 创建输出目录
    base_dir = os.path.join("output", f"{today_tag}_{theme_name}")
    raw_dir = os.path.join(base_dir, "raw")          # 无水印原图（传网盘交付买家）
    preview_dir = os.path.join(base_dir, "preview")  # 样机预览图（发小红书笔记）
    os.makedirs(raw_dir, exist_ok=True)
    os.makedirs(preview_dir, exist_ok=True)

    # 保存小红书文案
    copy_path = os.path.join(base_dir, "xiaohongshu_post.txt")
    with open(copy_path, "w", encoding="utf-8") as f:
        f.write(xhs_copy)

    # 批量生成 9 张壁纸及锁屏预览
    print("2. 开始批量生成 9 张竖屏高清壁纸与锁屏样机图...")
    preview_files = []
    for i, prompt in enumerate(prompts):
        idx_str = f"{i+1:02d}"
        raw_path = os.path.join(raw_dir, f"wallpaper_{idx_str}.jpg")
        preview_path = os.path.join(preview_dir, f"preview_{idx_str}.jpg")

        print(f"   正在生成第 {i+1}/9 张...")
        if generate_single_wallpaper(prompt, raw_path):
            render_lockscreen_preview(raw_path, preview_path, watermark)
            preview_files.append(preview_path)
        else:
            print(f"   [警告] 第 {i+1} 张生成失败，已跳过。")

    # 合成九宫格首图海报
    if len(preview_files) >= 6:
        cover_path = os.path.join(preview_dir, "00_cover_grid.jpg")
        render_cover_grid(preview_files, cover_path, theme_name)
        print(f"3. 小红书九宫格首图海报合成完毕: {cover_path}")

    print(f"\n全部完成！输出目录：{base_dir}")


if __name__ == "__main__":
    main()
