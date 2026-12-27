import os
import json
import base64
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List
import requests
from dotenv import load_dotenv

from image_studio import render_square_product_image, export_sample
from seo_metadata import metadata
from waffo_delivery import check_waffo_settings, publish_waffo_pack

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(_BASE_DIR, ".env"), override=True)

def _build_xhs_product_desc(plan: Dict[str, Any], raw_count: int) -> str:
    """生成可直接粘贴进小红书店铺/闲置虚拟商品详情页的转化文案"""
    if plan.get("xhs_product_desc"):
        return plan["xhs_product_desc"]

    theme = plan.get("theme_name", "精选美学壁纸")
    tags = " / ".join(plan.get("tags", ["极简美学", "高级感", "4K超清"])[:4])
    return (
        f"【{theme}】全套 {raw_count} 张 4K 超清无水印手机锁屏壁纸合集\n\n"
        f"✨ 风格关键词：{tags}\n"
        "📐 文件规格：2160×3840 像素，9:16 竖版 JPEG\n"
        "📱 适合手机锁屏和桌面，可根据屏幕比例调整显示范围\n"
        f"📦 包含内容：同系列 {raw_count} 张无水印壁纸，ZIP 压缩包"
    )

def _update_repo_catalog(gh_token: str, gh_repo: str, pack_meta: Dict[str, Any], *, sample_only=False):
    """更新公开目录，兼容旧条目并移除曾发布的下载字段。"""
    api_url = f"https://api.github.com/repos/{gh_repo}/contents/catalog.json"
    headers = {"Authorization": f"token {gh_token}", "Accept": "application/vnd.github.v3+json"}
    download_fields = {"zip_url", "original_zip_url", "preview_zip_url", "raw_urls"}

    for _ in range(3):
        response = requests.get(api_url, headers=headers, timeout=20)
        catalog = []
        sha = None
        if response.status_code != 404:
            response.raise_for_status()
            data = response.json()
            sha = data["sha"]
            if data.get("encoding") == "none":
                raw = requests.get(api_url, headers={**headers, "Accept": "application/vnd.github.raw+json"}, timeout=30)
                raw.raise_for_status()
                catalog = raw.json()
            else:
                catalog = json.loads(base64.b64decode(data["content"]))
            if not isinstance(catalog, list):
                raise ValueError("GitHub catalog.json must contain a list of wallpaper packs")

        if sample_only:
            previous = next(item for item in catalog if item.get("id") == pack_meta["id"])
            previous["sample_url"] = pack_meta["sample_url"]
        public_catalog = [] if sample_only else [{k: v for k, v in pack_meta.items() if k not in download_fields}]
        public_catalog.extend(
            {key: value for key, value in item.items() if key not in download_fields}
            for item in catalog
            if sample_only or item.get("id") != pack_meta["id"]
        )
        payload = {
            "message": f"chore(catalog): add pack {pack_meta['id']}",
            "content": base64.b64encode(
                json.dumps(public_catalog, ensure_ascii=False, indent=2).encode("utf-8")
            ).decode("utf-8"),
        }
        if sha:
            payload["sha"] = sha

        response = requests.put(api_url, json=payload, headers=headers, timeout=30)
        if response.status_code not in (409, 422):
            response.raise_for_status()
            print("    [海外站总目录] catalog.json 已自动同步更新！")
            return
    response.raise_for_status()


def sync_to_github_release(
    output_dir: str,
    tag_name: str,
    plan: Dict[str, Any],
    raw_paths: List[str],
    preview_paths: List[str],
    cover_path: str,
    cover_en_path: str = "",
) -> Dict[str, Any]:
    """发布 Release 资源，创建 Waffo 商品后再更新网站目录。"""
    gh_token = os.getenv("GH_ASSET_TOKEN", "").strip()
    gh_repo = os.getenv("GH_ASSET_REPO", "").strip()
    if not gh_token or not gh_repo:
        print("    [跳过发布] 未配置 GH_ASSET_TOKEN 或 GH_ASSET_REPO")
        return {}

    if len(raw_paths) != 9 or len(preview_paths) != 9:
        raise ValueError("Expected nine originals and nine previews")
    if not preview_paths or not (cover_path or cover_en_path):
        raise ValueError("A public wallpaper pack requires a cover and previews")

    preview_descriptions = []
    shots = plan.get("shots")
    if isinstance(shots, list) and len(shots) == len(preview_paths):
        for shot in shots:
            scene = shot.get("scene") if isinstance(shot, dict) else None
            preview_descriptions.append(" ".join(scene.split()) if isinstance(scene, str) else "")

    price_cents = check_waffo_settings()
    zip_path = Path(output_dir) / f"{tag_name}_4K_Pack.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, path in enumerate(raw_paths, 1):
            zf.write(path, arcname=f"4K_Wallpaper_{i:02d}.jpg")

    title = plan.get("en_title") or "Aesthetic 4K Wallpaper Pack"
    description = plan.get("en_description") or "4K UHD Mobile Wallpaper Collection"
    image_path = Path(output_dir) / f"{tag_name}_Waffo_Product.jpg"
    render_square_product_image(cover_en_path or cover_path, str(image_path))

    preview_zip_path = Path(output_dir) / f"{tag_name}_Preview_Pack.zip"
    with zipfile.ZipFile(preview_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        if cover_path:
            zf.write(cover_path, arcname="00_Cover_Grid.jpg")
        if cover_en_path:
            zf.write(cover_en_path, arcname="00_Cover_Grid_EN.jpg")
        for i, path in enumerate(preview_paths, 1):
            zf.write(path, arcname=f"Preview_{i:02d}.webp")

    headers = {"Authorization": f"token {gh_token}", "Accept": "application/vnd.github.v3+json"}
    release_api = f"https://api.github.com/repos/{gh_repo}/releases"
    payload = {
        "tag_name": tag_name,
        "name": f"{plan.get('theme_name', '')} | {title}",
        "body": description,
        "draft": False,
        "prerelease": False,
    }
    response = requests.post(release_api, json=payload, headers=headers, timeout=30)
    if response.status_code == 422:
        response = requests.get(f"{release_api}/tags/{tag_name}", headers=headers, timeout=20)
    response.raise_for_status()
    release = response.json()
    upload_url = release["upload_url"].split("{")[0]
    uploaded = {asset["name"]: asset for asset in release.get("assets", [])}

    def _up(file_path: str | Path, name: str, mime: str) -> str:
        existing = uploaded.get(name)
        if existing and existing["state"] == "uploaded":
            return existing["browser_download_url"]
        if existing and existing["state"] == "starter":
            response = requests.delete(existing["url"], headers=headers, timeout=20)
            response.raise_for_status()
        with open(file_path, "rb") as file:
            response = requests.post(
                upload_url,
                params={"name": name},
                headers={**headers, "Content-Type": mime},
                data=file,
                timeout=120,
            )
        response.raise_for_status()
        return response.json()["browser_download_url"]

    original_zip_url = _up(zip_path, zip_path.name, "application/zip")
    preview_zip_url = _up(preview_zip_path, preview_zip_path.name, "application/zip")
    cover_url = _up(cover_path, f"{tag_name}_cover.jpg", "image/jpeg") if cover_path else ""
    cover_en_url = _up(cover_en_path, f"{tag_name}_cover_en.jpg", "image/jpeg") if cover_en_path else ""
    preview_urls = [
        _up(path, f"{tag_name}_preview_{i:02d}.webp", "image/webp")
        for i, path in enumerate(preview_paths, 1)
    ]
    sample_url = None
    sample = Path(output_dir) / f"{tag_name}_sample_1080.jpg"
    try:
        export_sample(raw_paths[0], sample)
        sample_url = _up(sample, sample.name, "image/jpeg")
    except (OSError, ValueError, requests.RequestException) as error:
        print(f"::warning::Missing free sample for {tag_name}: {type(error).__name__}")

    product_image_url = _up(image_path, image_path.name, "image/jpeg")
    product = publish_waffo_pack(tag_name, title, description, product_image_url, price_cents)
    print(f"    [Waffo {product['waffo_environment']}] 已创建商品 {product['waffo_product_id']}，原图 ZIP 由 GitHub Release 提供")
    pack_meta = {
        "id": tag_name,
        "created_at": release["created_at"],
        "theme_zh": plan.get("theme_name", ""),
        "title_en": title,
        "description_en": description,
        "tags": plan.get("tags", []),
        "seo": metadata(plan),
        "resolution": "2160x3840",
        "count": len(raw_paths),
        "cover_url": cover_url,
        "cover_en_url": cover_en_url,
        "preview_urls": preview_urls,
        **product,
    }

    if sample_url:
        pack_meta["sample_url"] = sample_url
    if any(preview_descriptions):
        pack_meta["preview_descriptions"] = preview_descriptions

    meta_path = Path(output_dir) / "metadata.json"
    meta_path.write_text(json.dumps(pack_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    _up(meta_path, f"{tag_name}_metadata.json", "application/json")

    _update_repo_catalog(gh_token, gh_repo, pack_meta)
    print(f"    [GitHub Release 完成] 已上传封面、{len(preview_urls)} 张预览、两个独立 ZIP 和元数据")
    return {**pack_meta, "original_zip_url": original_zip_url, "preview_zip_url": preview_zip_url}


def send_feishu_notification(plan: Dict[str, Any], raw_count: int, pack_meta: Dict[str, Any]):
    """推送飞书双文案卡片：1. 小红书种草笔记文案  2. 小红书店铺/闲置商品详情页文案"""
    webhook = os.getenv("FEISHU_WEBHOOK", "").strip()
    if not webhook:
        print("    [飞书通知] 未配置 FEISHU_WEBHOOK，已跳过")
        return

    theme_zh = plan.get("theme_name", "今日壁纸")
    xhs_copy = plan.get("xhs_copy", "")
    product_desc = _build_xhs_product_desc(plan, raw_count)

    lines = [
        f"**中文标题：** {theme_zh}",
        f"**Pocket Fresco 英文标题：** {plan.get('en_title', '')}",
    ]
    if pack_meta.get("waffo_product_id"):
        lines.append(f"**Waffo 商品：** {pack_meta['waffo_product_id']}（原图 ZIP 由 GitHub Release 提供）")
    if pack_meta.get("original_zip_url"):
        lines.append(f"**📦 GitHub 原图 ZIP（百度网盘交付）：** {pack_meta['original_zip_url']}")
    if pack_meta.get("sample_url"):
        lines.append(f"**免费样图：** {pack_meta['sample_url']}")
    if pack_meta.get("preview_zip_url"):
        lines.append(f"**🖼️ 封面和样机预览 ZIP：** {pack_meta['preview_zip_url']}")

    title_prefix = "【Waffo 测试】" if pack_meta.get("waffo_environment") == "test_mode" else ""
    card = {
        "msg_type": "interactive",
        "card": {
            "header": {"title": {"tag": "plain_text", "content": f"🎨 {title_prefix}今日 4K 壁纸合集已出炉｜{theme_zh}"}, "template": "wathet"},
            "elements": [
                {"tag": "div", "text": {"tag": "lark_md", "content": "\n".join(lines)}},
                {"tag": "hr"},
                {"tag": "div", "text": {"tag": "lark_md", "content": f"**📝 一、小红书笔记种草文案（发帖直接复制）：**\n\n{xhs_copy}"}},
                {"tag": "hr"},
                {"tag": "div", "text": {"tag": "lark_md", "content": f"**🛍️ 二、挂闲置/小红书商品详情文案（上架直接复制）：**\n\n{product_desc}"}}
            ]
        }
    }
    try:
        response = requests.post(webhook, json=card, timeout=20)
    except requests.RequestException as error:
        print(f"    [飞书通知异常] 网络请求失败（{type(error).__name__}）")
        return
    if not response.ok:
        print(f"    [飞书通知异常] HTTP {response.status_code}")
        return
    try:
        result = response.json()
    except ValueError:
        print("    [飞书通知异常] 返回内容不是 JSON")
        return
    code = result.get("code", result.get("StatusCode")) if isinstance(result, dict) else None
    if str(code) != "0":
        error_code = str(code) if str(code).isascii() and str(code).isdecimal() else "未知"
        print(f"    [飞书通知异常] 飞书错误码 {error_code}")
        return
    print("    [飞书通知] 双文案卡片推送成功！")

def deliver_all(output_dir: str, plan: Dict[str, Any], raw_paths: List[str], preview_paths: List[str], cover_path: str, copy_path: str, cover_en_path: str = ""):
    print("\n3. 开始执行海外站全资产发布与飞书双文案推送...")
    tag_name = datetime.now().strftime("pack-%Y%m%d-%H%M%S")
    pack_meta = sync_to_github_release(
        output_dir, tag_name, plan, raw_paths, preview_paths, cover_path, cover_en_path,
    )
    send_feishu_notification(plan, len(raw_paths), pack_meta)
    return pack_meta
