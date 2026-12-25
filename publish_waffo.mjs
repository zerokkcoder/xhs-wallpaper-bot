import { readFileSync } from "node:fs";
import { TaxCategory, WaffoPancake, WaffoPancakeError } from "@waffo/pancake-ts";

async function publish() {
  const { packId, title, description, imageUrl, priceCents } = JSON.parse(readFileSync(0, "utf8"));
  const environment = process.env.WAFFO_ENVIRONMENT?.trim() || "test_mode";
  if (environment !== "test_mode" && environment !== "live_mode") {
    throw new Error("WAFFO_ENVIRONMENT must be test_mode or live_mode.");
  }
  const client = new WaffoPancake({
    merchantId: process.env.WAFFO_MERCHANT_ID.trim(),
    privateKey: process.env.WAFFO_PRIVATE_KEY.trim(),
  });

  const { data } = await client.graphql.query({ query: "query { stores { id status } }" });
  const stores = data?.stores?.filter((store) => store.status === "active") ?? [];
  const configuredStore = process.env.WAFFO_STORE_ID?.trim();
  const store = configuredStore
    ? stores.find(({ id }) => id === configuredStore)
    : stores.length === 1 ? stores[0] : undefined;
  if (!store) {
    throw new Error("Select an active store with WAFFO_STORE_ID when multiple stores are available.");
  }

  const digits = String(priceCents).padStart(3, "0");
  const amount = `${digits.slice(0, -2)}.${digits.slice(-2)}`;
  // Keep the original idempotency prefix so retries across a brand rename reuse the product.
  const { product } = await client.onetimeProducts.create({
    storeId: store.id,
    name: title,
    description,
    media: [{ type: "image", url: imageUrl, alt: title }],
    prices: { USD: { amount, taxCategory: TaxCategory.DigitalGoods } },
    metadata: { wallpaperPackId: packId },
  }, { idempotencyKey: `wallpapercat-${environment === "live_mode" ? "prod" : "test"}-${packId}` });

  const confirmedAmount = /^(\d+)(?:\.(\d{1,2}))?$/.exec(product.prices?.USD?.amount ?? "");
  const confirmedCents = confirmedAmount &&
    BigInt(confirmedAmount[1] + (confirmedAmount[2] ?? "").padEnd(2, "0"));
  if (!/^PROD_[A-Za-z0-9]+$/.test(product.id) || product.status !== "active" ||
      product.storeId !== store.id || confirmedCents !== BigInt(priceCents)) {
    throw new Error("Waffo returned an unexpected product, status, or USD price.");
  }

  console.log(JSON.stringify({
    waffo_product_id: product.id,
    waffo_environment: environment,
    price_cents: priceCents,
    currency: "USD",
  }));
}

try {
  await publish();
} catch (error) {
  console.error(error instanceof WaffoPancakeError
    ? `Waffo API request failed with HTTP ${error.status}.`
    : error.message);
  process.exitCode = 1;
}
