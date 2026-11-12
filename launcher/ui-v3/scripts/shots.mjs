// Playwright screenshots of every page and main state at 1280×800 and 1040×680.
// Usage: npm run build:mock && npm run shots            (all)
//        node scripts/shots.mjs home-ready settings (only names containing these words)
//        NOART=1 node scripts/shots.mjs home-ready   (no client art: public build / cache not ready -> *-noart-*.png)
// Serves build/ with `vite preview` on 127.0.0.1:4322 and writes PNGs to screenshots/.
import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const out = path.join(root, "screenshots");
mkdirSync(out, { recursive: true });
const BASE = process.env.BASE ?? "http://127.0.0.1:4322";

// name → query string (freeze=1 stops timers so shots are stable)
export const SHOTS = {
  "home-ready": "page=home&scenario=ready&maintenance=0",
  "home-slide2": "page=home&scenario=ready&maintenance=0&slide=1",
  "home-maintenance": "page=home&scenario=ready",
  "home-social-collapsed": "page=home&scenario=ready&social=collapsed&maintenance=0",
  "game-ready": "page=game&scenario=ready&maintenance=0",
  "game-update": "page=game&scenario=update&maintenance=0",
  "game-checking": "page=game&scenario=checking&maintenance=0",
  "game-downloading": "page=game&scenario=downloading&maintenance=0",
  "game-paused": "page=game&scenario=paused&maintenance=0",
  "game-verifying": "page=game&scenario=verifying&maintenance=0",
  "game-applying": "page=game&scenario=applying&maintenance=0",
  "game-launching": "page=game&scenario=launching&maintenance=0",
  "game-playing": "page=game&scenario=playing&maintenance=0",
  "game-error": "page=game&scenario=error&maintenance=0",
  "game-error-dialog": "page=game&scenario=error&dialog=error&maintenance=0",
  "game-repair": "page=game&scenario=repair&maintenance=0",
  "game-noprofile": "page=game&scenario=noprofile&maintenance=0",
  "game-blocked-login": "page=game&scenario=blocked-login&maintenance=0",
  "game-blocked-launcher": "page=game&scenario=blocked-launcher&maintenance=0",
  "game-realm-offline": "page=game&scenario=realm-offline&maintenance=0",
  "game-view-less": "page=game&scenario=ready&hero=less&maintenance=0",
  "welcome-signin": "scenario=signed-out",
  "news-list": "page=news&scenario=ready&maintenance=0",
  "news-article": "page=news&news=n-restoration&scenario=ready&maintenance=0",
  "patchnotes": "page=patchnotes&scenario=ready&maintenance=0",
  "armory": "page=armory&scenario=ready&maintenance=0",
  "database": "page=database&scenario=ready&maintenance=0",
  "screenshots": "page=screenshots&scenario=ready&maintenance=0",
  "stats": "page=stats&scenario=ready&maintenance=0",
  "account": "page=account&scenario=ready&maintenance=0",
  "addons": "page=addons&scenario=ready&maintenance=0",
  "settings": "page=settings&scenario=ready&maintenance=0",
  "diagnostics": "page=diagnostics&scenario=ready&maintenance=0",
  "wizard-source": "page=game&scenario=noprofile&wizard=3&maintenance=0",
  "wizard-folder": "page=game&scenario=noprofile&wizard=4&maintenance=0",
  "wizard-review": "page=game&scenario=noprofile&wizard=6&maintenance=0",
  "dialog-repair": "page=game&scenario=ready&dialog=repair&maintenance=0",
  "dialog-launch-prompt": "page=game&scenario=ready&dialog=launch-prompt&maintenance=0",
  "dialog-close-prompt": "page=game&scenario=ready&dialog=close-prompt&maintenance=0",
  "dialog-launcher-update": "page=home&scenario=ready&dialog=launcher-update&maintenance=0",
  "dialog-rollback": "page=patchnotes&scenario=ready&dialog=rollback&maintenance=0",
  "dialog-crash": "page=game&scenario=ready&dialog=crash&maintenance=0",
  "dialog-uninstall": "page=settings&scenario=ready&dialog=uninstall&maintenance=0",
  "panel-notifications": "page=home&scenario=update&panel=notifications&maintenance=0",
  "panel-chat": "page=home&scenario=ready&panel=chat&maintenance=0",
};
const SIZES = [
  [1280, 800],
  [1040, 680],
];

async function waitFor(url, ms = 20000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      const r = await fetch(url);
      if (r.ok) return;
    } catch {}
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`server not up: ${url}`);
}

const filter = process.argv.slice(2);
let server;
if (!process.env.BASE) {
  server = spawn(process.execPath, [path.join(root, "node_modules/vite/bin/vite.js"), "preview"], { cwd: root, stdio: "ignore" });
}
try {
  await waitFor(BASE);
  const browser = await chromium.launch();
  for (const [w, h] of SIZES) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    // NOART=1: what a public build / an empty runtime art cache looks like (every client-art request fails)
    if (process.env.NOART) await page.route("**/client-art/**", (r) => r.abort());
    page.on("pageerror", (e) => console.error(`[pageerror] ${e.message}`));
    page.on("console", (m) => m.type() === "error" && console.error(`[console] ${m.text()}`));
    for (const [name, qs] of Object.entries(SHOTS)) {
      if (filter.length && !filter.some((f) => name.includes(f))) continue;
      await page.goto(`${BASE}/?${qs}&freeze=1`, { waitUntil: "networkidle" });
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(1300);
      const file = path.join(out, `${name}${process.env.NOART ? "-noart" : ""}-${w}x${h}.png`);
      await page.screenshot({ path: file });
      console.log(file);
    }
    await ctx.close();
  }
  await browser.close();
} finally {
  server?.kill();
}
