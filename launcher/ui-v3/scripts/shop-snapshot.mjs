// Snapshot of the live shop catalog for the mock engine (src/lib/engine/mock-shop-live.json): the real category tree
// and every listed offer (name, category, icon, price, kind, origin, flags) plus the lines of each bundle, so mock
// screenshots / axe / shop tests show the real layout and counts. Read-only GETs against bb-api.
// Usage: node scripts/shop-snapshot.mjs [http://127.0.0.1:8095]
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const api = (process.argv[2] ?? "http://127.0.0.1:8095").replace(/\/$/, "");
const get = async (p) => {
  const r = await fetch(api + p);
  if (!r.ok) throw new Error(`${p}: HTTP ${r.status}`);
  return r.json();
};
const key = (icon) => (icon ? icon.replace(/\//g, "\\").split("\\").pop().replace(/\.blp$/i, "").replace(/^category-icon-/i, "").toLowerCase() : null);

const first = await get("/v1/shop/catalog?pageSize=60&page=1");
const offers = [...first.offers];
for (let p = 2; p * 60 < first.total + 60; p++) offers.push(...(await get(`/v1/shop/catalog?pageSize=60&page=${p}`)).offers);
const categories = first.categories.map((c) => ({ id: c.id, slug: c.slug, name: c.name, icon: key(c.icon), parentId: c.parentId ?? null, parentSlug: c.parent ?? null, sort: c.sort }));
const FIELDS = ["sku", "name", "categoryId", "icon", "quality", "priceDp", "itemId", "kind", "origin", "flags", "service", "allowableClass"];
const rows = offers.map((o) => FIELDS.map((f) => (f === "flags" ? o.flags.join(",") : (o[f] ?? null))));
const bundles = {};
for (const o of offers.filter((x) => x.kind === "bundle")) {
  const d = await get(`/v1/shop/offers/${encodeURIComponent(o.sku)}`);
  bundles[o.sku] = d.lines.map((l) => ({ sku: l.sku, name: l.name, itemId: l.itemId ?? null, icon: l.icon ?? null, quality: l.quality ?? null, priceDp: l.priceDp ?? null }));
}
const out = path.join(root, "src", "lib", "engine", "mock-shop-live.json");
writeFileSync(out, JSON.stringify({ source: `${api}/v1/shop/catalog`, takenAt: first.now, total: first.total, categories, fields: FIELDS, rows, bundles }) + "\n");
console.log(`${out}: ${categories.length} categories, ${rows.length} offers, ${Object.keys(bundles).length} bundles`);
