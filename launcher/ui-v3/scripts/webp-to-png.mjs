// Re-encode WebP images as PNG in headless Chromium (no native image deps), for the launcher-art sub-feed (D-036): the
// app serves only .png images, and Windows PowerShell's System.Drawing cannot read WebP.
// Usage: node scripts/webp-to-png.mjs <out-dir> <source.webp>=<name>.png [...]
//        node scripts/webp-to-png.mjs <out-dir> @<list file>   (one <source.webp>=<name>.png per line; avoids the
//        Windows command-line limit with the ~1,600 shop renders)
// Used by tools/publish/stage-launcher-art.ps1 for the shop-* lines of launcher/tools/client-art-pack.list.
import { chromium } from "@playwright/test";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import path from "node:path";

const [out, ...args] = process.argv.slice(2);
const pairs = args.flatMap((a) =>
  a.startsWith("@") ? readFileSync(a.slice(1), "utf8").split(/\r?\n/).map((l) => l.trim()).filter(Boolean) : [a]);
if (!out || !pairs.length || !existsSync(out)) {
  console.error("usage: node scripts/webp-to-png.mjs <existing out-dir> <source.webp>=<name>.png ...");
  process.exit(2);
}
const browser = await chromium.launch();
const page = await browser.newPage();
await page.route("http://conv.local/**", (r) => {
  const p = decodeURIComponent(new URL(r.request().url()).searchParams.get("f") ?? "");
  if (!p) return r.fulfill({ body: "<!doctype html><title>conv</title>", contentType: "text/html" });
  return r.fulfill({ body: readFileSync(p), contentType: "image/webp" });
});
await page.goto("http://conv.local/");
for (const pair of pairs) {
  const [src, name] = pair.split("=");
  if (!/^[a-z0-9-]+\.png$/.test(name ?? "")) throw new Error(`bad output name: ${pair}`);
  const data = await page.evaluate(async (url) => {
    const img = new Image();
    img.src = url;
    await img.decode();
    const c = document.createElement("canvas");
    c.width = img.naturalWidth;
    c.height = img.naturalHeight;
    c.getContext("2d").drawImage(img, 0, 0);
    return c.toDataURL("image/png");
  }, `http://conv.local/img?f=${encodeURIComponent(src)}`);
  writeFileSync(path.join(out, name), Buffer.from(data.split(",")[1], "base64"));
  console.log(`${name}`);
}
await browser.close();
