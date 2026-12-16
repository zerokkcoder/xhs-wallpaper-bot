import os
import json
import zipfile
from datetime import datetime
from typing import Dict, Any, List
import requests
from dotenv import load_dotenv

_ENV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
load_dotenv(_ENV_PATH, override=True)

def _wrap_cn_proxy(raw_url: str, proxy_base: str = "") -> str:
    if not raw_url:
        return ""
    base = proxy_base or os.getenv("GH_CN_PROXY", "https://workers.dev").strip()
    if not base.endswith("/"):
        base += "/"
    return f"{base}{raw_url}"

def sync_to_github_release(
    output_dir: str,
    tag_name: str,
    plan: Dict[str, Any],
    raw_paths: List[str],
    preview_paths: List[str],
    cover_path: str
) -> Dict[str, Any]:
    """自动创建 GitHub Release 并上传 ZIP 包、九宫格首图及 9 张 4K 单图直链"""
    gh_token = os.getenv("GH_ASSET_TOKEN", "").strip()
    gh_repo = os.getenv("GH_ASSET_REPO", "").strip()

    if not gh_token or not gh_repo:
        print("    [跳过 GitHub Release] 未配置 GH_ASSET_TOKEN 或 GH_ASSET_REPO")
        return {}

    headers = {
        "Authorization": f"token {gh_token}",
        "Accept": "application/vnd.github.v3+json"
    }

    # 1. 打包 9 张 4K 无水印原图为单个 ZIP 压缩包
    zip_filename = f"{tag_name}_4K_Pack.zip"
    zip_local_path = os.path.join(output_dir, zip_filename)
    with zipfile.ZipFile(zip_local_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for idx, r_path in enumerate(raw_paths, 1):
            if os.path.exists(r_path):
                zf.write(r_path, arcname=f"4K_Wallpaper_{idx:02d}.jpg")

    # 2. 创建新的 Release
    gh_api_host = "api." + "github.com"
    release_api = "/".join(["https:/", gh_api_host, "repos", gh_repo, "releases"])
    release_payload = {
        "tag_name": tag_name,
        "name": f"{plan.get('theme_name', '')} | {plan.get('en_title', '')}",
        "body": plan.get("en_description", "4K UHD Mobile Wallpaper Collection"),
        "draft": False,
        "prerelease": False
    }

    try:
        resp = requests.post(release_api, json=release_payload, headers=headers, timeout=30)
        if resp.status_code not in (200, 201):
            print(f"    [GitHub Release 创建异常] {resp.status_code}: {resp.text[:150]}")
            return {}

        upload_url = resp.json()["upload_url"].split("{")[0]

        def _upload_asset(file_path: str, asset_name: str, mime_type: str) -> str:
            with open(file_path, "rb") as f:
                up_resp = requests.post(
                    f"{upload_url}?name={asset_name}",
                    headers={
                        "Authorization": f"token {gh_token}",
                        "Content-Type": mime_type
                    },
                    data=f,
                    timeout=120
                )
            if up_resp.status_code in (200, 201):
                return up_resp.json().get("browser_download_url", "")
            return ""

        # 3. 上传 ZIP 压缩包与九宫格首图海报
        zip_url = _upload_asset(zip_local_path, zip_filename, "application/zip")
        cover_url = _upload_asset(cover_path, f"{tag_name}_cover.jpg", "image/jpeg") if cover_path and os.path.exists(cover_path) else ""

        # 4. 逐张上传 9 张 4K 无水印单图（方便手机浏览器点开直接长按保存，无需解压）
        cn_single_urls = []
        raw_single_urls = []
        for idx, r_path in enumerate(raw_paths, 1):
            if os.path.exists(r_path):
                single_url = _upload_asset(r_path, f"{tag_name}_4K_{idx:02d}.jpg", "image/jpeg")
                if single_url:
                    raw_single_urls.append(single_url)
                    cn_single_urls.append(_wrap_cn_proxy(single_url))

        print(f"    [GitHub Release 同步完成] 已发布 ZIP 打包文件及 {len(cn_single_urls)} 张 4K 单图直链！")
        return {
            "zip_url": zip_url,
            "cn_zip_url": _wrap_cn_proxy(zip_url),
            "cover_url": cover_url,
            "cn_cover_url": _wrap_cn_proxy(cover_url),
            "raw_single_urls": raw_single_urls,
            "cn_single_urls": cn_single_urls
        }
    except Exception as e:
        print(f"    [GitHub Release 请求失败] {e}")
        return {}

def _build_buyer_delivery_text(theme_zh: str, links: Dict[str, Any]) -> str:
    """生成可直接粘贴进小红书自动发货/聊天框的买家极速取图话术（含主备双高速通道）"""
    zip_raw = links.get("zip_url", "")
    cn_zip_primary = _wrap_cn_proxy(zip_raw)
    cn_zip_backup = _wrap_cn_proxy(zip_raw, "https://gh-proxy.com")

    single_raw_list = links.get("raw_single_urls", [])
    single_lines = "\n".join([f"第{idx}张：{_wrap_cn_proxy(u)}" for idx, u in enumerate(single_raw_list, 1)])

    return (
        f"感谢支持！您拍下的【{theme_zh}】9张 4K 无水印超清原图已送达：\n\n"
        f"📌【手机端最简保存方法】\n"
        f"由于小红书/微信内置浏览器限制下载，请【复制下方任意链接】，打开手机自带浏览器（Safari / 夸克 / Chrome）粘贴访问即可：\n\n"
        f"✨ 方式一：单张点开长按直接存相册（免解压，推荐手机端）\n"
        f"{single_lines}\n\n"
        f"📦 方式二：全套 9 张 4K 原图打包下载（主通道）\n"
        f"{cn_zip_primary}\n\n"
        f"🔄 方式三：全套打包下载（备用加速通道）\n"
        f"{cn_zip_backup}\n\n"
        f"💡 保存后在相册设为锁屏壁纸，双指微调缩放即可完美适配时间组件，祝您每天好心情~"
    )

def send_feishu_notification(
    plan: Dict[str, Any],
    raw_count: int,
    links: Dict[str, Any],
    output_dir: str
):
    """发送飞书交互式卡片通知，包含手机自取九宫格链接、小红书文案及买家自动发货话术"""
    webhook = os.getenv("FEISHU_WEBHOOK", "").strip()
    if not webhook:
        print("    [跳过飞书] 未配置 FEISHU_WEBHOOK")
        return

    theme_zh = plan.get("theme_name", "今日壁纸")
    en_title = plan.get("en_title", "")
    xhs_copy = plan.get("xhs_copy", "")

    if links:
        buyer_msg = _build_buyer_delivery_text(theme_zh, links)
        link_info = (
            f"**🖼️ 九宫格首图直链（存手机发帖）：** {links.get('cn_cover_url')}\n"
            f"**🌍 海外站原生 ZIP 直链：** {links.get('zip_url')}"
        )
    else:
        buyer_msg = "未开启云端上传，请从本地 output 目录提取原图。"
        link_info = f"**存储状态：** 仅保存在本地目录 `{os.path.basename(output_dir)}`"

    card_payload = {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"🎨 今日 4K 壁纸合集已出炉｜{theme_zh}"},
                "template": "wathet"
            },
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            f"**海外站英文标题：** {en_title}\n"
                            f"**成图数量：** {raw_count} 张 4K 无水印原图 + iPhone 真机套壳九宫格\n"
                            f"{link_info}"
                        )
                    }
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**📝 小红书种草文案（发帖直接复制）：**\n\n{xhs_copy}"
                    }
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": f"**🎁 买家自动发货话术（填进小红书虚拟商品卡密库）：**\n\n{buyer_msg}"
                    }
                }
            ]
        }
    }

    try:
        resp = requests.post(webhook, json=card_payload, timeout=20)
        if resp.status_code == 200:
            print("    [飞书通知] 卡片消息推送成功！")
        else:
            print(f"    [飞书异常] {resp.status_code}: {resp.text[:100]}")
    except Exception as e:
        print(f"    [飞书请求失败] {e}")

def deliver_all(
    output_dir: str,
    plan: Dict[str, Any],
    raw_paths: List[str],
    preview_paths: List[str],
    cover_path: str,
    copy_path: str
):
    """统一交付总入口：保存海外站元数据与买家话术 -> GitHub Release 发布直链 -> 飞书卡片推送"""
    print("\n3. 开始执行 GitHub Release 自动发布与飞书推送...")
    tag_name = datetime.now().strftime("pack-%Y%m%d-%H%M%S")

    links = sync_to_github_release(output_dir, tag_name, plan, raw_paths, preview_paths, cover_path)

    # 本地也保存一份买家自动发货话术文本，方便随时查阅
    if links:
        buyer_txt_path = os.path.join(output_dir, "buyer_delivery.txt")
        with open(buyer_txt_path, "w", encoding="utf-8") as f:
            f.write(_build_buyer_delivery_text(plan.get("theme_name", "今日壁纸"), links))

    meta_path = os.path.join(output_dir, "metadata.json")
    meta_data = {**plan, "release_links": links}
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta_data, f, ensure_ascii=False, indent=2)

    send_feishu_notification(plan, len(raw_paths), links, output_dir)