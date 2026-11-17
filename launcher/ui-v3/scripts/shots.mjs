// Playwright screenshots of every page and main state at 1280×800 and 1040×680.
// Usage: npm run build:mock && npm run shots            (all)
//        node scripts/shots.mjs home-ready settings (only names containing these words)
//        NOART=1 node scripts/shots.mjs home-ready   (no client art: public build / cache not ready -> *-noart-*.png)
//        FRESH=1 ...   (a new real account: no friends, no Discord, no notices -> *-fresh-*.png; mock ?fresh=1)
//        SHOTS_LANG=de,ru node scripts/shots.mjs home-ready settings   (UI language via the mock's ?lang= -> *-de-*.png, *-ru-*.png)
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
  // pre-download of the next patch (LAUNCHER.md §3.13): offered, downloading, paused, ready with the go-live countdown
  "game-predl-available": "page=game&scenario=predl-available&maintenance=0",
  "game-predl-downloading": "page=game&scenario=predl-downloading&maintenance=0",
  "game-predl-paused": "page=game&scenario=predl-paused&maintenance=0",
  "game-predl-ready": "page=game&scenario=predl-ready&maintenance=0",
  "settings-predl": "page=settings&scenario=ready&maintenance=0 | text=Updates & downloads",
  "welcome-signin": "scenario=signed-out",
  "news-list": "page=news&scenario=ready&maintenance=0",
  "news-article": "page=news&news=n-restoration&scenario=ready&maintenance=0",
  "patchnotes": "page=patchnotes&scenario=ready&maintenance=0",
  "armory": "page=armory&scenario=ready&maintenance=0",
  // armory 3D view: the mock has no client data, so the viewer shows its neutral placeholder
  "armory-3d": "page=armory&scenario=ready&maintenance=0 | scroll:main=300",
  "armory-compare": "page=armory&scenario=ready&maintenance=0 | .cmp && .results .row:nth-child(2)",
  "armory-compare-gear": "page=armory&scenario=ready&maintenance=0 | .cmp && .results .row:nth-child(2) && scroll:main=520",
  // atherion:// deep links (cold start: the mock's ?deeplink= acts like the shell's pending link). the link names one
  // mock armory character (Thorgrim is the default first hit); no page= so the link beats the start page.
  "deeplink-armory": "deeplink=atherion%3A%2F%2Farmory%2FYsolde&scenario=ready&maintenance=0",
  "deeplink-shop": "deeplink=atherion%3A%2F%2Fshop%2Fmount-big-battle-bear&scenario=ready&maintenance=0",
  // invalid (digit in the name): ignored, the launcher opens its start page as usual
  "deeplink-invalid": "deeplink=atherion%3A%2F%2Farmory%2FYsolde1&scenario=ready&maintenance=0",
  // Talent Builder (mock: one invented tree layout for every class; the app reads the real trees from the client)
  "talents": "page=talents&scenario=ready&maintenance=0",
  "talents-build": "page=talents&talents=1-53253121-5&scenario=ready&maintenance=0",
  "talents-tooltip": "page=talents&talents=1-53253121-5&scenario=ready&maintenance=0 | hover:[aria-label^='Battle Rhythm']",
  "talents-tooltip-locked": "page=talents&talents=1-53253121-5&scenario=ready&maintenance=0 | hover:.tree:nth-child(3) [aria-label^='Rising Tide']",
  "talents-level": "page=talents&talents=8-532.20&scenario=ready&maintenance=0",
  "talents-import-error": "page=talents&scenario=ready&maintenance=0 | enter:#talent-import=1-0009",
  "deeplink-talents": "deeplink=atherion%3A%2F%2Ftalents%2F11-5325-53&scenario=ready&maintenance=0",
  "database": "page=database&scenario=ready&maintenance=0",
  "screenshots": "page=screenshots&scenario=ready&maintenance=0",
  "stats": "page=stats&scenario=ready&maintenance=0",
  "account": "page=account&scenario=ready&maintenance=0",
  "addons": "page=addons&scenario=ready&maintenance=0",
  // the player's own add-ons (Interface\AddOns + AddOns.txt, ?addons=mine opens the tab): catalog by family, search, share code, import preview, delete
  "addons-mine": "page=addons&addons=mine&scenario=ready&maintenance=0",
  "addons-search": "page=addons&addons=mine&scenario=ready&maintenance=0 | type:#addon-search=dbm",
  "addons-export": "page=addons&addons=mine&scenario=ready&maintenance=0 | [data-testid=addon-export]",
  "addons-import": "page=addons&addons=mine&scenario=ready&maintenance=0 | enter:#addon-import-code=ATHA1.eyJ2IjoxLCJuIjoiUmFpZCBuaWdodCIsImEiOlsiQXRsYXNMb290IiwiQmFnbm9uIiwiREJNLUNvcmUiLCJEQk0tR1VJIiwiREJNLU1DIiwiRGV0YWlscyIsIk9tbmlDQyIsIlF1ZXN0aWUiXSwiYyI6eyJhZGRvbi5hdGxhc2xvb3QiOlsiQXRsYXNMb290Il0sImFkZG9uLnF1ZXN0aWUiOlsiUXVlc3RpZSJdfX0",
  "addons-delete": "page=addons&addons=mine&scenario=ready&maintenance=0 | [data-testid='addon-del-DBM-Core']",
  "addons-playing": "page=addons&addons=mine&scenario=playing&maintenance=0",
  "settings": "page=settings&scenario=ready&maintenance=0",
  "diagnostics": "page=diagnostics&scenario=ready&maintenance=0",
  // Report a bug (bb-api POST /v1/bugs, GET /v1/bugs/mine): form + My reports, empty-form errors, summary preview, logo menu entry
  "bugs": "page=bugs&scenario=ready&maintenance=0",
  "bugs-errors": "page=bugs&scenario=ready&maintenance=0 | form[data-testid=bug-form] button[type=submit]",
  "bugs-summary": "page=bugs&scenario=ready&maintenance=0 | .attach .btn",
  "bugs-menu": "page=home&scenario=ready&maintenance=0 | .brand",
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
  // launcher QoL: what's new after a self-update, unread markers (NEWS badge + dots), play time on the Stats page
  "dialog-whats-new": "page=home&scenario=ready&dialog=whats-new&maintenance=0",
  "qol-news-unread": "page=home&scenario=ready&maintenance=0 | .tab:nth-child(2)",
  "qol-patchnotes-unread": "page=patchnotes&scenario=ready&maintenance=0",
  "qol-stats-playtime": "page=stats&scenario=ready&maintenance=0 | scroll:main=520",
  "panel-notifications": "page=home&scenario=update&panel=notifications&maintenance=0",
  "panel-chat": "page=home&scenario=ready&panel=chat&maintenance=0",
  // P20.16 shop (mock /v1/shop/*); "qs | selector" clicks the selector before the shot
  "shop-home": "page=shop&scenario=ready&maintenance=0",
  "shop-badge": "page=home&scenario=ready&maintenance=0",
  "shop-balance": "page=shop&scenario=ready&maintenance=0 | .bal",
  "shop-browse": "page=shop&shopview=browse&scenario=ready&maintenance=0",
  "shop-category": "page=shop&shopview=browse&cat=mounts&scenario=ready&maintenance=0",
  "shop-deals": "page=shop&shopview=browse&sale=1&scenario=ready&maintenance=0",
  "shop-search": "page=shop&shopview=browse&q=tiger&scenario=ready&maintenance=0",
  "shop-suggest": "page=shop&scenario=ready&maintenance=0 | type:#shop-q=spec",
  "shop-empty-search": "page=shop&shopview=browse&q=zzzz&scenario=ready&maintenance=0",
  "shop-detail": "page=shop&sku=mount-swift-spectral-tiger&scenario=ready&maintenance=0",
  "shop-detail-owned": "page=shop&sku=mount-riding-turtle&scenario=ready&maintenance=0",
  "shop-detail-locked": "page=shop&sku=app-tabard-of-the-forge&scenario=ready&maintenance=0",
  "shop-detail-bundle": "page=shop&sku=bundle-bb-alpha-masters-founder&scenario=ready&maintenance=0",
  "shop-detail-service": "page=shop&sku=svc-race-change&scenario=ready&maintenance=0",
  "shop-checkout": "page=shop&sku=mount-big-battle-bear&checkout=buy&scenario=ready&maintenance=0",
  "shop-cart": "page=shop&sku=mount-big-battle-bear&checkout=cart&scenario=ready&maintenance=0",
  "shop-gift": "page=shop&sku=bt-1000&checkout=gift&scenario=ready&maintenance=0",
  "shop-order-placed": "page=shop&sku=mount-big-battle-bear&checkout=buy&scenario=ready&maintenance=0 | .modal .btn.primary",
  "shop-lowfunds": "page=shop&sku=mount-big-battle-bear&checkout=buy&shop=lowfunds&scenario=ready&maintenance=0",
  "shop-wishlist": "page=shop&shopview=wishlist&scenario=ready&maintenance=0",
  "shop-orders": "page=shop&shopview=orders&scenario=ready&maintenance=0",
  "shop-ledger": "page=shop&shopview=orders&scenario=ready&maintenance=0 | [role=radio]:nth-child(2)",
  "shop-payments": "page=shop&shopview=orders&scenario=ready&maintenance=0 | [role=radio]:nth-child(3)",
  "shop-points": "page=shop&shopview=points&scenario=ready&maintenance=0",
  "shop-points-paying": "page=shop&shopview=points&scenario=ready&maintenance=0 | .pack .btn",
  "shop-points-public": "page=shop&shopview=points&shop=public&scenario=ready&maintenance=0",
  "shop-offline": "page=shop&shopview=browse&shop=offline&scenario=ready&maintenance=0",
  "shop-locked": "page=shop&sku=mount-big-battle-bear&shop=locked&scenario=ready&maintenance=0",
  "shop-empty": "page=shop&shopview=browse&shop=empty&scenario=ready&maintenance=0",
  "shop-disabled": "page=shop&shop=disabled&scenario=ready&maintenance=0",
  // shop=live: exactly the live store (scripts/shop-snapshot.mjs): no featured / sale / new offers, real category tree
  "shop-live-home": "page=shop&shop=live&scenario=ready&maintenance=0",
  "shop-live-appearances": "page=shop&shopview=browse&cat=appearances&shop=live&scenario=ready&maintenance=0",
  "shop-live-subcategory": "page=shop&shopview=browse&cat=spell-visuals&shop=live&scenario=ready&maintenance=0",
  "shop-live-services": "page=shop&shopview=browse&cat=character-services&shop=live&scenario=ready&maintenance=0",
  "shop-live-deals": "page=shop&shopview=browse&sale=1&shop=live&scenario=ready&maintenance=0",
  "shop-live-detail": "page=shop&sku=v-106948&shop=live&scenario=ready&maintenance=0",
  "shop-live-bundle": "page=shop&sku=b-archmage-s-reliquary-bundle&shop=live&scenario=ready&maintenance=0",
  "shop-live-scrolled": "page=shop&shopview=browse&cat=mounts&shop=live&scenario=ready&maintenance=0 | scroll:main=2000",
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
// SHOTS_LANG=de,ru: one pass per UI language (empty = the stored / default language, file names without a suffix)
const LANGS = process.env.SHOTS_LANG && /^[a-z]{2}(,[a-z]{2})*$/.test(process.env.SHOTS_LANG) ? process.env.SHOTS_LANG.split(",") : [""];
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
    for (const lang of LANGS)
    for (const [name, qs] of Object.entries(SHOTS)) {
      if (filter.length && !filter.some((f) => name.includes(f))) continue;
      const [q, act] = qs.split(" | ");
      await page.goto(`${BASE}/?${q}&freeze=1${process.env.FRESH ? "&fresh=1" : ""}${lang ? `&lang=${lang}` : ""}`, { waitUntil: "networkidle" });
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(1300);
      if (act?.startsWith("type:")) {
        const [sel, text] = act.slice(5).split("=");
        await page.fill(sel, "");
        await page.type(sel, text, { delay: 30 });
        await page.waitForTimeout(700);
      } else if (act?.startsWith("hover:")) {
        await page.hover(act.slice(6));
        await page.waitForTimeout(400);
      } else if (act?.startsWith("enter:")) {
        const [sel, text] = act.slice(6).split("=");
        await page.fill(sel, text);
        await page.press(sel, "Enter");
        await page.evaluate(() => document.querySelector("[role=alert]")?.scrollIntoView({ block: "center" }));
        await page.waitForTimeout(500);
      } else if (act?.startsWith("scroll:")) {
        const [sel, y] = act.slice(7).split("=");
        await page.evaluate(([s, top]) => document.querySelector(s)?.scrollTo({ top: Number(top), behavior: "instant" }), [sel, y]);
        await page.waitForTimeout(600);
      } else if (act) {
        // "a && b": click each in turn
        for (const sel of act.split(" && ")) {
          if (sel.startsWith("scroll:")) {
            const [el, y] = sel.slice(7).split("=");
            await page.evaluate(([s, top]) => document.querySelector(s)?.scrollTo({ top: Number(top), behavior: "instant" }), [el, y]);
          } else await page.click(sel);
          await page.waitForTimeout(900);
        }
      }
      const file = path.join(out, `${name}${process.env.NOART ? "-noart" : ""}${process.env.FRESH ? "-fresh" : ""}${lang ? `-${lang}` : ""}-${w}x${h}.png`);
      await page.screenshot({ path: file });
      console.log(file);
    }
    await ctx.close();
  }
  await browser.close();
} finally {
  server?.kill();
}
