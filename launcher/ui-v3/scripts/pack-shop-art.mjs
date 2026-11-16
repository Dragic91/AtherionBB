// Dev/mock only: copies the art of the mock's live shop snapshot (src/lib/engine/mock-shop-live.json) into
// static/client-art (gitignored, client-origin, D-032) so mock screenshots look like the app: the per-offer renders
// (assets-private/shop-renders/<sku>/{card,hero}.webp, the launcher-art sub-feed in the app) and the item icons
// (assets-private/icons|shopicons/<slug>.png, else this PC's runtime shop-art cache). PNG icons keep their bytes under
// the .webp name the mock asks for (Chromium sniffs the image format). Missing files are skipped and counted.
// Usage: node scripts/pack-shop-art.mjs [--pack <assets-private dir>]
import { copyFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const ai = process.argv.indexOf("--pack");
const pack = ai > 0 ? process.argv[ai + 1] : path.resolve(root, "../../../assets-private");
const out = path.join(root, "static", "client-art");
const live = JSON.parse(readFileSync(path.join(root, "src", "lib", "engine", "mock-shop-live.json"), "utf8"));
const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
if (!existsSync(pack)) {
  console.error(`pack-shop-art: asset pack not found: ${pack}`);
  process.exit(1);
}
mkdirSync(out, { recursive: true });
const runtime = process.env.LOCALAPPDATA ? path.join(process.env.LOCALAPPDATA, "Bronzebeard", "Launcher", "shop-art") : null;
const iconSrc = (s) => [path.join(pack, "icons", `${s}.png`), path.join(pack, "shopicons", `${s}.png`), runtime && path.join(runtime, `shopicon-${s}.png`)].find((f) => f && existsSync(f));

const iconIdx = live.fields.indexOf("icon");
const icons = new Set(live.rows.map((r) => r[iconIdx]).filter(Boolean));
for (const lines of Object.values(live.bundles)) for (const l of lines) if (l.icon) icons.add(l.icon);
let n = 0, miss = 0;
for (const i of icons) {
  const f = iconSrc(slug(i));
  if (f) (copyFileSync(f, path.join(out, `shopicon-${slug(i)}.webp`)), n++);
  else miss++;
}
let r = 0, rmiss = 0;
for (const row of live.rows) {
  for (const k of ["card", "hero"]) {
    const f = path.join(pack, "shop-renders", row[0], `${k}.webp`);
    if (existsSync(f)) (copyFileSync(f, path.join(out, `shoprender-${slug(row[0])}-${k}.webp`)), r++);
    else rmiss++;
  }
}
console.log(`pack-shop-art: ${n} icons (${miss} not found), ${r} renders (${rmiss} not found) -> ${out}`);
