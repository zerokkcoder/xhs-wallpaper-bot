import os
import json
import base64
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List
import requests
from dotenv import load_dotenv

from dodo_delivery import publish_dodo_pack
from image_studio import render_dodo_product_image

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
        f"📐 画质规格：2160×3840 真 4K 超清分辨率，无任何水印、无压缩\n"
        f"📱 适配机型：完美适配 iPhone 13/14/15/16 全系及安卓全面屏手机（已预留顶部锁屏时间视觉留白）\n"
        f"📦 包含内容：精选同系列 {raw_count} 张无水印原图（下单后秒发网盘下载链接，永久有效可随时保存）\n"
        f"⚠️ 温馨提示：虚拟数字商品一经发货不支持退换，感谢理解与支持~"
    )

def _update_repo_catalog(gh_token: str, gh_repo: str, pack_meta: Dict[str, Any]):
    """更新公开目录，兼容旧条目并移除曾发布的下载字段。"""
    api_url = f"https://api.github.com/repos/{gh_repo}/contents/catalog.json"
    headers = {"Authorization": f"token {gh_token}", "Accept": "application/vnd.github.v3+json"}
    download_fields = {"zip_url", "preview_zip_url", "raw_urls"}

    for _ in range(3):
        response = requests.get(api_url, headers=headers, timeout=20)
        catalog = []
        sha = None
        if response.status_code != 404:
            response.raise_for_status()
            data = response.json()
            sha = data["sha"]
            catalog = json.loads(base64.b64decode(data["content"]))
            if not isinstance(catalog, list):
                raise ValueError("GitHub catalog.json must contain a list of wallpaper packs")

        public_catalog = [pack_meta]
        public_catalog.extend(
            {key: value for key, value in item.items() if key not in download_fields}
            for item in catalog
            if item.get("id") != pack_meta["id"]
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
    *,
    dodo_environment: str = "live_mode",
) -> Dict[str, Any]:
    """上传 Dodo 交付包，并在 GitHub Release 归档原图 ZIP 和预览。"""
    gh_token = os.getenv("GH_ASSET_TOKEN", "").strip()
    gh_repo = os.getenv("GH_ASSET_REPO", "").strip()
    if not gh_token or not gh_repo:
        print("    [跳过发布] 未配置 GH_ASSET_TOKEN 或 GH_ASSET_REPO")
        return {}

    if not raw_paths:
        raise ValueError("At least one original wallpaper is required")
    if not preview_paths or not (cover_path or cover_en_path):
        raise ValueError("A public wallpaper pack requires a cover and previews")

    zip_path = Path(output_dir) / f"{tag_name}_4K_Pack.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, path in enumerate(raw_paths, 1):
            zf.write(path, arcname=f"4K_Wallpaper_{i:02d}.jpg")

    title = plan.get("en_title") or "Aesthetic 4K Wallpaper Pack"
    description = plan.get("en_description") or "4K UHD Mobile Wallpaper Collection"
    image_path = Path(output_dir) / f"{tag_name}_Dodo_Product.jpg"
    render_dodo_product_image(cover_en_path or cover_path, str(image_path))
    product = publish_dodo_pack(
        tag_name, title, description, zip_path, dodo_environment, image_path=image_path,
    )
    print(f"    [Dodo] 原图 ZIP 和 1:1 商品图已上传到商品 {product['dodo_product_id']}")
    if dodo_environment == "test_mode":
        print("    [Dodo 测试模式] 请在测试后台打开商品并验证支付与下载")

    preview_zip_path = Path(output_dir) / f"{tag_name}_Preview_Pack.zip"
    with zipfile.ZipFile(preview_zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        if cover_path:
            zf.write(cover_path, arcname="00_Cover_Grid.jpg")
        if cover_en_path:
            zf.write(cover_en_path, arcname="00_Cover_Grid_EN.jpg")
        for i, path in enumerate(preview_paths, 1):
            zf.write(path, arcname=f"Preview_{i:02d}.jpg")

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
        _up(path, f"{tag_name}_preview_{i:02d}.jpg", "image/jpeg")
        for i, path in enumerate(preview_paths, 1)
    ]
    pack_meta = {
        "id": tag_name,
        "created_at": release["created_at"],
        "theme_zh": plan.get("theme_name", ""),
        "title_en": title,
        "description_en": description,
        "tags": plan.get("tags", []),
        "resolution": "2160x3840",
        "count": len(raw_paths),
        "cover_url": cover_url,
        "cover_en_url": cover_en_url,
        "preview_urls": preview_urls,
        **product,
        "dodo_environment": dodo_environment,
    }

    meta_path = Path(output_dir) / "metadata.json"
    meta_path.write_text(json.dumps(pack_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    _up(meta_path, f"{tag_name}_metadata.json", "application/json")

    _update_repo_catalog(gh_token, gh_repo, pack_meta)
    print(f"    [GitHub Release 完成] 已上传封面、{len(preview_urls)} 张预览、两个独立 ZIP 和元数据")
    return {**pack_meta, "original_zip_url": original_zip_url, "preview_zip_url": preview_zip_url}


def send_feishu_notification(
    plan: Dict[str, Any], raw_count: int, pack_meta: Dict[str, Any], *, test_mode: bool = False
):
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
        f"**海外站英文标题：** {plan.get('en_title', '')}",
    ]
    if pack_meta.get("dodo_product_id"):
        lines.append(f"**海外站商品：** {pack_meta['dodo_product_id']}（原图 ZIP 由 Dodo 交付）")
    if pack_meta.get("original_zip_url"):
        lines.append(f"**📦 GitHub 原图 ZIP（百度网盘交付）：** {pack_meta['original_zip_url']}")
    if pack_meta.get("preview_zip_url"):
        lines.append(f"**🖼️ 封面和样机预览 ZIP：** {pack_meta['preview_zip_url']}")

    title_prefix = "【Dodo 测试】" if test_mode else ""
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
    dodo_environment = os.getenv("DODO_PAYMENTS_ENVIRONMENT", "").strip() or "live_mode"
    pack_meta = sync_to_github_release(
        output_dir, tag_name, plan, raw_paths, preview_paths, cover_path, cover_en_path,
        dodo_environment=dodo_environment,
    )
    send_feishu_notification(plan, len(raw_paths), pack_meta, test_mode=dodo_environment == "test_mode")
