// axe-core accessibility check (WCAG 2.x A/AA rules) of key screens. Fails on serious/critical.
// Usage: npm run build:mock && npm run axe
import { chromium } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const BASE = process.env.BASE ?? "http://127.0.0.1:4322";
const PAGES = {
  home: "page=home&scenario=ready",
  game: "page=game&scenario=ready&maintenance=0",
  "game-downloading": "page=game&scenario=downloading",
  settings: "page=settings&scenario=ready&maintenance=0",
  // D-042 game executable switch (Settings → Game & launch, the 64-bit release preview)
  "settings-game": "page=settings&scenario=ready&maintenance=0&releaseExe=Atherion.exe | .snav button:nth-child(2) | wait:#gexe-pristine",
  welcome: "scenario=signed-out",
  // two-step sign-in (mock account TOTP, code 123456)
  "welcome-2fa": "scenario=signed-out | fill:#acc=TOTP | fill:#pw=mockpass | .submit | wait:#otp",
  "welcome-2fa-wrong": "scenario=signed-out | fill:#acc=TOTP | fill:#pw=mockpass | .submit | wait:#otp | fill:#otp=000000 | .submit | wait:.error-text",
  "welcome-2fa-recovery": "scenario=signed-out | fill:#acc=TOTP | fill:#pw=mockpass | .submit | wait:#otp | .switch | wait:#rc",
  account: "page=account&scenario=ready&maintenance=0",
  addons: "page=addons&scenario=ready&maintenance=0",
  diagnostics: "page=diagnostics&scenario=ready&maintenance=0",
  news: "page=news&news=n-restoration&scenario=ready&maintenance=0",
  patchnotes: "page=patchnotes&scenario=ready&maintenance=0",
  armory: "page=armory&scenario=ready&maintenance=0",
  "armory-compare": "page=armory&scenario=ready&maintenance=0 | .cmp | wait:.hint | .results .row:nth-child(2) | wait:.compare",
  database: "page=database&scenario=ready&maintenance=0",
  talents: "page=talents&talents=1-53253121-5&scenario=ready&maintenance=0",
  screenshots: "page=screenshots&scenario=ready&maintenance=0",
  stats: "page=stats&scenario=ready&maintenance=0",
  "game-view-less": "page=game&scenario=ready&hero=less&maintenance=0",
  "dialog-error": "page=game&scenario=error&dialog=error&maintenance=0",
  notifications: "page=home&scenario=update&panel=notifications&maintenance=0",
  chat: "page=home&scenario=ready&panel=chat&maintenance=0",
  wizard: "page=game&scenario=noprofile&wizard=3&maintenance=0",
  // P20.16 shop ("qs | selector" clicks the selector first)
  "shop-home": "page=shop&scenario=ready&maintenance=0",
  "shop-browse": "page=shop&shopview=browse&scenario=ready&maintenance=0",
  "shop-category-filters": "page=shop&shopview=browse&cat=mounts&sale=1&scenario=ready&maintenance=0",
  "shop-detail": "page=shop&sku=mount-swift-spectral-tiger&scenario=ready&maintenance=0",
  "shop-detail-bundle": "page=shop&sku=bundle-bb-alpha-masters-founder&scenario=ready&maintenance=0",
  "shop-checkout": "page=shop&sku=mount-big-battle-bear&checkout=cart&scenario=ready&maintenance=0",
  "shop-gift": "page=shop&sku=bt-1000&checkout=gift&scenario=ready&maintenance=0",
  "shop-order-placed": "page=shop&sku=mount-big-battle-bear&checkout=buy&scenario=ready&maintenance=0 | .modal .btn.primary",
  "shop-wishlist": "page=shop&shopview=wishlist&scenario=ready&maintenance=0",
  "shop-orders": "page=shop&shopview=orders&scenario=ready&maintenance=0",
  "shop-ledger": "page=shop&shopview=orders&scenario=ready&maintenance=0 | [role=radio]:nth-child(2)",
  "shop-points": "page=shop&shopview=points&scenario=ready&maintenance=0",
  "shop-offline": "page=shop&shopview=browse&shop=offline&scenario=ready&maintenance=0",
  "shop-balance": "page=shop&scenario=ready&maintenance=0 | .bal",
  "shop-disabled": "page=shop&shop=disabled&scenario=ready&maintenance=0",
};
let server;
if (!process.env.BASE) server = spawn(process.execPath, [path.join(root, "node_modules/vite/bin/vite.js"), "preview"], { cwd: root, stdio: "ignore" });
const report = {};
let bad = 0;
try {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE)).ok) break; } catch {} await new Promise((r) => setTimeout(r, 250)); }
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  for (const [name, qs] of Object.entries(PAGES)) {
    // steps after the query: "fill:<selector>=<value>", "wait:<selector>", else a selector to click
    const [q, ...acts] = qs.split(" | ");
    await page.goto(`${BASE}/?${q}&freeze=1`, { waitUntil: "networkidle" });
    await page.waitForTimeout(1200);
    for (const act of acts) {
      if (act.startsWith("fill:")) {
        const i = act.indexOf("=");
        await page.fill(act.slice(5, i), act.slice(i + 1));
      } else if (act.startsWith("wait:")) {
        await page.waitForSelector(act.slice(5), { timeout: 5000 });
        await page.waitForTimeout(300);
      } else {
        await page.click(act);
        await page.waitForTimeout(800);
      }
    }
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"]).analyze();
    const v = r.violations.map((x) => ({ id: x.id, impact: x.impact, help: x.help, nodes: x.nodes.length, sample: x.nodes[0]?.target?.join(" ") }));
    const serious = v.filter((x) => x.impact === "serious" || x.impact === "critical");
    bad += serious.length;
    report[name] = { passes: r.passes.length, violations: v };
    console.log(`${name}: ${r.passes.length} rules pass, ${v.length} violations (${serious.length} serious/critical)`);
    for (const x of v) console.log(`   [${x.impact}] ${x.id} ×${x.nodes} — ${x.help} — ${x.sample}`);
    if (process.env.AXE_VERBOSE) for (const x of r.violations) for (const n of x.nodes) console.log("      ", n.target.join(" "));
  }
  await browser.close();
  writeFileSync(path.join(root, "screenshots", "axe-report.json"), JSON.stringify(report, null, 2));
} finally {
  server?.kill();
}
process.exit(bad ? 1 : 0);
