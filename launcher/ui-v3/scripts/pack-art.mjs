// Copies the launcher's share of the private asset pack (D-032) into static/client-art (gitignored, dev/mock only).
// List: launcher/tools/client-art-pack.list. Images are cropped/trimmed and re-encoded to WebP in headless Chromium
// (no native image deps); videos and posters are copied as-is. Updates static/client-art/manifest.json (origin: client).
// Usage: node scripts/pack-art.mjs [--pack <assets-private dir>]   (default: ../../../assets-private from the repo)
import { chromium } from "@playwright/test";
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const repo = path.resolve(root, "../..");
const ai = process.argv.indexOf("--pack");
const pack = ai > 0 ? process.argv[ai + 1] : path.resolve(repo, "../assets-private");
const out = path.join(root, "static", "client-art");
const list = readFileSync(path.join(repo, "launcher", "tools", "client-art-pack.list"), "utf8");
if (!existsSync(pack)) {
  console.error(`pack-art: asset pack not found: ${pack}`);
  process.exit(1);
}
mkdirSync(out, { recursive: true });

const entries = [];
for (const [i, raw] of list.split(/\r?\n/).entries()) {
  const line = raw.split("#")[0].trim();
  if (!line) continue;
  const [src, dst, use = "", opts = ""] = line.split("|").map((s) => s.trim());
  if (!src || !/^[a-z0-9-]+\.(webp|webm|mp4|jpg)$/.test(dst ?? "")) throw new Error(`client-art-pack.list:${i + 1}: bad line`);
  const o = { src, dst, use, crop: null, trim: false };
  for (const t of opts.split(/\s+/).filter(Boolean)) {
    const [k, v] = t.split("=");
    if (k === "crop") o.crop = v.split(",").map(Number);
    if (k === "trim") o.trim = true;
  }
  entries.push(o);
}

const manifestPath = path.join(out, "manifest.json");
const manifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, "utf8")) : { origin: "client", note: "client-origin art (D-032): private feed only, never commit or publish", files: {} };

// Images go through a headless page served from a fake origin (canvas stays untainted).
const browser = await chromium.launch();
const page = await browser.newPage();
await page.route("http://pack.local/**", (r) => {
  const rel = decodeURIComponent(new URL(r.request().url()).pathname.slice(1));
  if (!rel) return r.fulfill({ body: "<!doctype html><title>pack</title>", contentType: "text/html" });
  const f = path.join(pack, rel);
  return r.fulfill({ body: readFileSync(f), contentType: f.endsWith(".png") ? "image/png" : f.endsWith(".webp") ? "image/webp" : "image/jpeg" });
});
await page.goto("http://pack.local/");

for (const e of entries) {
  const from = path.join(pack, e.src);
  const to = path.join(out, e.dst);
  const name = e.dst.replace(/\.[a-z0-9]+$/, "");
  let w = 0, h = 0;
  if (/\.(webm|mp4|jpg)$/.test(e.dst) || (e.dst.endsWith(".webp") && e.src.endsWith(".webp") && !e.crop && !e.trim)) {
    copyFileSync(from, to);
  } else {
    const r = await page.evaluate(async ({ url, crop, trim }) => {
      const img = new Image();
      img.src = url;
      await img.decode();
      let [x0, y0, x1, y1] = crop ?? [0, 0, img.naturalWidth, img.naturalHeight];
      const c = document.createElement("canvas");
      c.width = img.naturalWidth;
      c.height = img.naturalHeight;
      const g = c.getContext("2d");
      g.drawImage(img, 0, 0);
      if (trim) {
        const d = g.getImageData(0, 0, c.width, c.height).data;
        let a = c.width, b = c.height, m = 0, n = 0;
        for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) if (d[(y * c.width + x) * 4 + 3] > 8) { a = Math.min(a, x); b = Math.min(b, y); m = Math.max(m, x + 1); n = Math.max(n, y + 1); }
        [x0, y0, x1, y1] = [a, b, m, n];
      }
      const o = document.createElement("canvas");
      o.width = x1 - x0;
      o.height = y1 - y0;
      o.getContext("2d").drawImage(c, x0, y0, o.width, o.height, 0, 0, o.width, o.height);
      return { data: o.toDataURL("image/webp", 0.9), w: o.width, h: o.height };
    }, { url: `http://pack.local/${e.src.replace(/\\/g, "/")}`, crop: e.crop, trim: e.trim });
    writeFileSync(to, Buffer.from(r.data.split(",")[1], "base64"));
    w = r.w;
    h = r.h;
  }
  manifest.files[name + (e.dst.endsWith(".webm") ? ".webm" : "")] = { source: `assets-private/${e.src}`, use: e.use, ...(w ? { width: w, height: h } : {}), bytes: statSync(to).size, origin: "client" };
  console.log(`${e.dst.padEnd(40)} ${w ? `${w}x${h}` : "copied"}  ${statSync(to).size} B`);
}
// P20.16 per-offer renders (assets-private/shop-renders/<sku>/{card,hero}.webp, another agent's output): every folder,
// named like art.ts shopRender(): shoprender-<sku slug>-<card|hero>. model.glb is not copied (no 3D in the launcher yet).
const renders = path.join(pack, "shop-renders");
if (existsSync(renders)) {
  const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80);
  let n = 0;
  for (const sku of readdirSync(renders)) {
    for (const kind of ["card", "hero"]) {
      const from = path.join(renders, sku, `${kind}.webp`);
      if (!existsSync(from)) continue;
      const name = `shoprender-${slug(sku)}-${kind}`;
      copyFileSync(from, path.join(out, `${name}.webp`));
      manifest.files[name] = { source: `assets-private/shop-renders/${sku}/${kind}.webp`, use: "shop product render", bytes: statSync(from).size, origin: "client" };
      n++;
    }
  }
  console.log(`shop renders: ${n} files`);
}
await browser.close();
writeFileSync(manifestPath, JSON.stringify(manifest, null, 1));
console.log(`pack-art: ${entries.length} files -> ${out}`);
