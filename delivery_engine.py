import os
import json
import base64
import zipfile
from datetime import datetime
from typing import Dict, Any, List
import requests
from dotenv import load_dotenv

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
    """自动更新仓库根目录的 catalog.json，供海外收费壁纸站直接读取渲染"""
    gh_api_host = "api." + "github.com"
    api_url = "/".join(["https:/", gh_api_host, "repos", gh_repo, "contents", "catalog.json"])
    headers = {"Authorization": f"token {gh_token}", "Accept": "application/vnd.github.v3+json"}

    catalog = []
    sha = None
    try:
        r = requests.get(api_url, headers=headers, timeout=20)
        if r.status_code == 200:
            data = r.json()
            sha = data.get("sha")
            raw_content = base64.b64decode(data.get("content", "")).decode("utf-8")
            catalog = json.loads(raw_content)
    except Exception:
        catalog = []

    catalog = [item for item in catalog if item.get("id") != pack_meta["id"]]
    catalog.insert(0, pack_meta)

    payload: Dict[str, Any] = {
        "message": f"chore(catalog): add pack {pack_meta['id']}",
        "content": base64.b64encode(json.dumps(catalog, ensure_ascii=False, indent=2).encode("utf-8")).decode("utf-8")
    }
    if sha:
        payload["sha"] = sha

    try:
        put_resp = requests.put(api_url, json=payload, headers=headers, timeout=30)
        if put_resp.status_code in (200, 201):
            print("    [海外站总目录] catalog.json 已自动同步更新！")
    except Exception as e:
        print(f"    [catalog.json 更新异常] {e}")

def sync_to_github_release(
    output_dir: str,
    tag_name: str,
    plan: Dict[str, Any],
    raw_paths: List[str],
    preview_paths: List[str],
    cover_path: str,
    cover_en_path: str = ""
) -> Dict[str, Any]:
    """上传海外收费壁纸站所需的全部资产：ZIP包 + 中英文九宫格封面 + 9张公开预览图 + 9张4K原图 + metadata.json"""
    gh_token = os.getenv("GH_ASSET_TOKEN", "").strip()
    gh_repo = os.getenv("GH_ASSET_REPO", "").strip()
    if not gh_token or not gh_repo:
        print("    [跳过 GitHub Release] 未配置 GH_ASSET_TOKEN 或 GH_ASSET_REPO")
        return {}

    zip_filename = f"{tag_name}_4K_Pack.zip"
    zip_local = os.path.join(output_dir, zip_filename)
    with zipfile.ZipFile(zip_local, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, p in enumerate(raw_paths, 1):
            if os.path.exists(p):
                zf.write(p, arcname=f"4K_Wallpaper_{i:02d}.jpg")

    preview_zip_filename = f"{tag_name}_Preview_Pack.zip"
    preview_zip_local = os.path.join(output_dir, preview_zip_filename)
    with zipfile.ZipFile(preview_zip_local, "w", zipfile.ZIP_DEFLATED) as zf:
        if cover_path and os.path.exists(cover_path):
            zf.write(cover_path, arcname="00_Cover_Grid.jpg")
        if cover_en_path and os.path.exists(cover_en_path):
            zf.write(cover_en_path, arcname="00_Cover_Grid_EN.jpg")
        for i, p in enumerate(preview_paths, 1):
            if os.path.exists(p):
                zf.write(p, arcname=f"Preview_{i:02d}.jpg")

    headers = {"Authorization": f"token {gh_token}", "Accept": "application/vnd.github.v3+json"}
    gh_api_host = "api." + "github.com"
    release_api = "/".join(["https:/", gh_api_host, "repos", gh_repo, "releases"])
    payload = {
        "tag_name": tag_name,
        "name": f"{plan.get('theme_name', '')} | {plan.get('en_title', '')}",
        "body": plan.get("en_description", "4K UHD Mobile Wallpaper Collection"),
        "draft": False,
        "prerelease": False
    }

    try:
        resp = requests.post(release_api, json=payload, headers=headers, timeout=30)
        if resp.status_code not in (200, 201):
            print(f"    [GitHub Release 异常] {resp.status_code}: {resp.text[:120]}")
            return {}
        upload_url = resp.json()["upload_url"].split("{")[0]

        def _up(file_path: str, name: str, mime: str) -> str:
            if not file_path or not os.path.exists(file_path):
                return ""
            with open(file_path, "rb") as f:
                r = requests.post(f"{upload_url}?name={name}", headers={"Authorization": f"token {gh_token}", "Content-Type": mime}, data=f, timeout=120)
            return r.json().get("browser_download_url", "") if r.status_code in (200, 201) else ""

        zip_url = _up(zip_local, zip_filename, "application/zip")
        preview_zip_url = _up(preview_zip_local, preview_zip_filename, "application/zip")
        cover_url = _up(cover_path, f"{tag_name}_cover.jpg", "image/jpeg")
        cover_en_url = _up(cover_en_path, f"{tag_name}_cover_en.jpg", "image/jpeg")
        preview_urls = [u for i, p in enumerate(preview_paths, 1) if (u := _up(p, f"{tag_name}_preview_{i:02d}.jpg", "image/jpeg"))]
        raw_urls = [u for i, p in enumerate(raw_paths, 1) if (u := _up(p, f"{tag_name}_4K_{i:02d}.jpg", "image/jpeg"))]

        pack_meta = {
            "id": tag_name,
            "created_at": datetime.now().isoformat(),
            "theme_zh": plan.get("theme_name", ""),
            "title_en": plan.get("en_title", "Aesthetic 4K Wallpaper Pack"),
            "description_en": plan.get("en_description", ""),
            "tags": plan.get("tags", []),
            "resolution": "2160x3840",
            "count": len(raw_urls),
            "cover_url": cover_url,
            "cover_en_url": cover_en_url,
            "preview_urls": preview_urls,
            "zip_url": zip_url,
            "preview_zip_url": preview_zip_url,
            "raw_urls": raw_urls
        }

        meta_local = os.path.join(output_dir, "metadata.json")
        with open(meta_local, "w", encoding="utf-8") as f:
            json.dump(pack_meta, f, ensure_ascii=False, indent=2)
        _up(meta_local, f"{tag_name}_metadata.json", "application/json")

        _update_repo_catalog(gh_token, gh_repo, pack_meta)
        print(f"    [GitHub Release 完成] 已上传中英文封面、{len(preview_urls)}张预览、{len(raw_urls)}张4K原图、原图ZIP、预览ZIP及元数据！")
        return pack_meta
    except Exception as e:
        print(f"    [GitHub Release 异常] {e}")
        return {}

def send_feishu_notification(plan: Dict[str, Any], raw_count: int, pack_meta: Dict[str, Any]):
    """推送飞书双文案卡片：1. 小红书种草笔记文案  2. 小红书店铺/闲置商品详情页文案"""
    webhook = os.getenv("FEISHU_WEBHOOK", "").strip()
    if not webhook:
        return

    theme_zh = plan.get("theme_name", "今日壁纸")
    xhs_copy = plan.get("xhs_copy", "")
    product_desc = _build_xhs_product_desc(plan, raw_count)

    lines = [
        f"**海外站英文标题：** {plan.get('en_title', '')}",
        f"**Release 资产：** 2封面 + {raw_count}预览 + {raw_count}原图 + 2个ZIP + JSON 已全部归档"
    ]
    if pack_meta.get("zip_url"):
        lines.append(f"**🌍 4K 原图 ZIP：** {pack_meta['zip_url']}")
    if pack_meta.get("preview_zip_url"):
        lines.append(f"**🖼️ 九宫格+预览图 ZIP：** {pack_meta['preview_zip_url']}")

    card = {
        "msg_type": "interactive",
        "card": {
            "header": {"title": {"tag": "plain_text", "content": f"🎨 今日 4K 壁纸合集已出炉｜{theme_zh}"}, "template": "wathet"},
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
        requests.post(webhook, json=card, timeout=20)
        print("    [飞书通知] 双文案卡片推送成功！")
    except Exception as e:
        print(f"    [飞书通知异常] {e}")

def deliver_all(output_dir: str, plan: Dict[str, Any], raw_paths: List[str], preview_paths: List[str], cover_path: str, copy_path: str, cover_en_path: str = ""):
    print("\n3. 开始执行海外站全资产发布与飞书双文案推送...")
    tag_name = datetime.now().strftime("pack-%Y%m%d-%H%M%S")
    pack_meta = sync_to_github_release(output_dir, tag_name, plan, raw_paths, preview_paths, cover_path, cover_en_path)
    send_feishu_notification(plan, len(raw_paths), pack_meta)
