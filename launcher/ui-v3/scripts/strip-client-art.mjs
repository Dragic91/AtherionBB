// The app build must never contain client-origin art (D-032): Vite copies static/ into build/, so
// static/client-art (dev only, gitignored) is removed from build/ here and the result is checked.
// The app loads that art at runtime from the local cache instead (src/lib/art.ts, src-tauri/src/art.rs).
import { existsSync, readFileSync, readdirSync, rmSync, statSync } from "node:fs";
import { join } from "node:path";

const build = new URL("../build/", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
// The one exception: the owner's Atherion logo art (not client art) in build/brand/, allowed only as WebP files that are
// byte-identical to the committed brand kit (repo brand/atherion/web/).
const kit = new URL("../../../brand/atherion/web/", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
const isBrand = (rel, p) => {
  const m = /^[\\/]?brand[\\/](atherion-(?:crest|emblem)-\d+\.webp)$/.exec(rel);
  return !!m && existsSync(join(kit, m[1])) && readFileSync(join(kit, m[1])).equals(readFileSync(p));
};
rmSync(join(build, "client-art"), { recursive: true, force: true });
const bad = [];
(function walk(dir) {
  for (const n of readdirSync(dir)) {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) walk(p);
    else if (/client-art|\.(webp|blp|png|jpe?g|webm|mp4)$/i.test(p.slice(build.length)) && !isBrand(p.slice(build.length), p)) bad.push(p);
  }
})(build);
if (!existsSync(join(build, "index.html"))) {
  console.error("strip-client-art: build/index.html missing");
  process.exit(1);
}
if (bad.length) {
  console.error("strip-client-art: client-origin or raster image files in build/:\n" + bad.join("\n"));
  process.exit(1);
}
console.log("strip-client-art: build/ contains no client art (brand/: Atherion logo files identical to brand/atherion/web/)");
