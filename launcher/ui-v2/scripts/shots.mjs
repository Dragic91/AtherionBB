// Playwright screenshots of every page and main state at 1280×800 and 1040×680.
// Usage: npm run build && npm run shots            (all)
//        node scripts/shots.mjs home-ready settings (only names containing these words)
// Serves build/ with `vite preview` on 127.0.0.1:4321 and writes PNGs to screenshots/.
import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const out = path.join(root, "screenshots");
mkdirSync(out, { recursive: true });
const BASE = process.env.BASE ?? "http://127.0.0.1:4321";

// name → query string (freeze=1 stops timers so shots are stable)
export const SHOTS = {
  "home-update": "page=home&scenario=update",
  "home-downloading": "page=home&scenario=downloading",
  "home-paused": "page=home&scenario=paused",
  "home-verifying": "page=home&scenario=verifying",
  "home-ready": "page=home&scenario=ready&maintenance=0",
  "home-playing": "page=home&scenario=playing&maintenance=0&slide=1",
  "home-checking": "page=home&scenario=checking&slide=2",
  "home-error": "page=home&scenario=error&dialog=error",
  "home-repair": "page=home&scenario=repair&maintenance=0",
  "home-realm-offline": "page=home&scenario=realm-offline&maintenance=0",
  "home-social-collapsed": "page=home&scenario=ready&social=collapsed&maintenance=0",
  "welcome-signin": "scenario=signed-out",
  "news-list": "page=news&scenario=ready&maintenance=0",
  "news-article": "page=news&news=n-120&scenario=ready&maintenance=0",
  "patchnotes": "page=patchnotes&scenario=ready&maintenance=0",
  "armory": "page=armory&scenario=ready&maintenance=0",
  "database": "page=database&scenario=ready&maintenance=0",
  "screenshots": "page=screenshots&scenario=ready&maintenance=0",
  "stats": "page=stats&scenario=ready&maintenance=0",
  "account": "page=account&scenario=ready&maintenance=0",
  "addons": "page=addons&scenario=ready&maintenance=0",
  "settings": "page=settings&scenario=ready&maintenance=0",
  "diagnostics": "page=diagnostics&scenario=ready&maintenance=0",
  "wizard-source": "page=home&scenario=noprofile&wizard=3&maintenance=0",
  "wizard-folder": "page=home&scenario=noprofile&wizard=4&maintenance=0",
  "wizard-review": "page=home&scenario=noprofile&wizard=6&maintenance=0",
  "dialog-repair": "page=home&scenario=ready&dialog=repair&maintenance=0",
  "dialog-launch-prompt": "page=home&scenario=ready&dialog=launch-prompt&maintenance=0",
  "dialog-launcher-update": "page=home&scenario=ready&dialog=launcher-update&maintenance=0",
  "dialog-rollback": "page=patchnotes&scenario=ready&dialog=rollback&maintenance=0",
  "dialog-crash": "page=home&scenario=ready&dialog=crash&maintenance=0",
  "panel-notifications": "page=home&scenario=update&panel=notifications",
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
    page.on("pageerror", (e) => console.error(`[pageerror] ${e.message}`));
    page.on("console", (m) => m.type() === "error" && console.error(`[console] ${m.text()}`));
    for (const [name, qs] of Object.entries(SHOTS)) {
      if (filter.length && !filter.some((f) => name.includes(f))) continue;
      await page.goto(`${BASE}/?${qs}&freeze=1`, { waitUntil: "networkidle" });
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(1300);
      const file = path.join(out, `${name}-${w}x${h}.png`);
      await page.screenshot({ path: file });
      console.log(file);
    }
    await ctx.close();
  }
  await browser.close();
} finally {
  server?.kill();
}
