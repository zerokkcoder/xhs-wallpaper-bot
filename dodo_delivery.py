import os
from pathlib import Path

import requests


DODO_API_HOSTS = {
    "live_mode": "https://live.dodopayments.com",
    "test_mode": "https://test.dodopayments.com",
}
MAX_FILE_SIZE = 500 * 1024 * 1024


def publish_dodo_pack(
    pack_id: str, title: str, description: str, zip_path: Path, environment: str
) -> str:
    """Upload the ZIP before creating the one-time product that grants access."""
    if environment not in DODO_API_HOSTS:
        raise ValueError("DODO_PAYMENTS_ENVIRONMENT must be live_mode or test_mode")

    api_key = os.getenv("DODO_PAYMENTS_API_KEY", "").strip()
    if not api_key:
        raise ValueError("DODO_PAYMENTS_API_KEY is required to publish the original ZIP")

    try:
        price_cents = int(os.getenv("DODO_WALLPAPER_PRICE_CENTS", ""))
    except ValueError as error:
        raise ValueError("DODO_WALLPAPER_PRICE_CENTS must be a positive integer") from error
    if price_cents <= 0:
        raise ValueError("DODO_WALLPAPER_PRICE_CENTS must be a positive integer")
    if zip_path.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("The original ZIP exceeds Dodo's 500 MiB file limit")

    def post(path: str, operation: str, **kwargs) -> dict:
        response = requests.post(
            f"{DODO_API_HOSTS[environment]}{path}",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Idempotency-Key": f"wallpaper-{pack_id}-{operation}",
            },
            timeout=(10, 180),
            **kwargs,
        )
        response.raise_for_status()
        return response.json()

    entitlement = post(
        "/entitlements",
        "entitlement",
        json={
            "name": f"{title} — 4K files",
            "integration_type": "digital_files",
            "integration_config": {
                "digital_file_ids": [],
                "instructions": "Download and unzip the archive to access your 4K wallpapers.",
            },
            "metadata": {"pack_id": pack_id},
        },
    )
    entitlement_id = entitlement["id"]

    with zip_path.open("rb") as archive:
        upload = post(
            f"/entitlements/{entitlement_id}/files",
            "upload",
            files=[
                ("filename", (None, zip_path.name)),
                ("file", (zip_path.name, archive, "application/zip")),
            ],
        )
    if not upload.get("file_id"):
        raise RuntimeError("Dodo did not return a file ID for the original ZIP")

    product = post(
        "/products",
        "product",
        json={
            "name": title,
            "description": description,
            "price": {"type": "one_time_price", "currency": "USD", "price": price_cents},
            "tax_category": "digital_products",
            "entitlements": [{"entitlement_id": entitlement_id}],
            "metadata": {"pack_id": pack_id},
        },
    )
    if not product.get("product_id"):
        raise RuntimeError("Dodo did not return a product ID")
    return product["product_id"]
