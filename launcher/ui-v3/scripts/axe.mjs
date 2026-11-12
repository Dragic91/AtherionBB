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
  welcome: "scenario=signed-out",
  account: "page=account&scenario=ready&maintenance=0",
  addons: "page=addons&scenario=ready&maintenance=0",
  diagnostics: "page=diagnostics&scenario=ready&maintenance=0",
  news: "page=news&news=n-restoration&scenario=ready&maintenance=0",
  patchnotes: "page=patchnotes&scenario=ready&maintenance=0",
  armory: "page=armory&scenario=ready&maintenance=0",
  database: "page=database&scenario=ready&maintenance=0",
  screenshots: "page=screenshots&scenario=ready&maintenance=0",
  stats: "page=stats&scenario=ready&maintenance=0",
  "game-view-less": "page=game&scenario=ready&hero=less&maintenance=0",
  "dialog-error": "page=game&scenario=error&dialog=error&maintenance=0",
  notifications: "page=home&scenario=update&panel=notifications&maintenance=0",
  chat: "page=home&scenario=ready&panel=chat&maintenance=0",
  wizard: "page=game&scenario=noprofile&wizard=3&maintenance=0",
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
    await page.goto(`${BASE}/?${qs}&freeze=1`, { waitUntil: "networkidle" });
    await page.waitForTimeout(1200);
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
