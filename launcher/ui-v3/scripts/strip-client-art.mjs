// The app build must never contain client-origin art (D-032): Vite copies static/ into build/, so
// static/client-art (dev only, gitignored) is removed from build/ here and the result is checked.
// The app loads that art at runtime from the local cache instead (src/lib/art.ts, src-tauri/src/art.rs).
import { existsSync, readdirSync, rmSync, statSync } from "node:fs";
import { join } from "node:path";

const build = new URL("../build/", import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1");
rmSync(join(build, "client-art"), { recursive: true, force: true });
const bad = [];
(function walk(dir) {
  for (const n of readdirSync(dir)) {
    const p = join(dir, n);
    if (statSync(p).isDirectory()) walk(p);
    else if (/client-art|\.(webp|blp|png|jpe?g|webm|mp4)$/i.test(p.slice(build.length))) bad.push(p);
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
console.log("strip-client-art: build/ contains no client art");
