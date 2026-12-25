import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Literal, TypedDict


PROJECT_DIR = Path(__file__).resolve().parent


class PublishedProduct(TypedDict):
    waffo_product_id: str
    waffo_environment: Literal["test_mode", "live_mode"]
    price_cents: int
    currency: Literal["USD"]


def check_waffo_settings() -> int:
    environment = os.getenv("WAFFO_ENVIRONMENT", "").strip() or "test_mode"
    if environment not in ("test_mode", "live_mode"):
        raise ValueError("WAFFO_ENVIRONMENT must be test_mode or live_mode")
    for name in ("WAFFO_MERCHANT_ID", "WAFFO_PRIVATE_KEY"):
        if not os.getenv(name, "").strip():
            raise ValueError(f"{name} is required to publish a Waffo product")
    if not shutil.which("node") or not (PROJECT_DIR / "node_modules/@waffo/pancake-ts").is_dir():
        raise RuntimeError("Install Node.js 22 or later and run npm ci in the bot repository")

    value = os.getenv("WAFFO_WALLPAPER_PRICE_CENTS", "").strip() or "299"
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) <= 2**53 - 1:
        raise ValueError("WAFFO_WALLPAPER_PRICE_CENTS must be a positive integer in USD cents")
    return int(value)


def publish_waffo_pack(
    pack_id: str, title: str, description: str, image_url: str, price_cents: int
) -> PublishedProduct:
    result = subprocess.run(
        ["node", str(PROJECT_DIR / "publish_waffo.mjs")],
        input=json.dumps({
            "packId": pack_id,
            "title": title,
            "description": description,
            "imageUrl": image_url,
            "priceCents": price_cents,
        }),
        cwd=PROJECT_DIR,
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=90,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Waffo product creation failed")
    return json.loads(result.stdout)
