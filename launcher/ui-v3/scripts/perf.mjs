// Lighthouse-style perf probe on the production build: FCP, LCP, DOMContentLoaded, bytes by type,
// with and without 4x CPU throttling. Writes screenshots/perf-report.json.
import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const BASE = process.env.BASE ?? "http://127.0.0.1:4322";
let server;
if (!process.env.BASE) server = spawn(process.execPath, [path.join(root, "node_modules/vite/bin/vite.js"), "preview"], { cwd: root, stdio: "ignore" });
const out = {};
try {
  for (let i = 0; i < 80; i++) { try { if ((await fetch(BASE)).ok) break; } catch {} await new Promise((r) => setTimeout(r, 250)); }
  const browser = await chromium.launch();
  for (const cpu of [1, 4]) {
    for (const [name, qs] of Object.entries({ home: "page=home&scenario=ready", welcome: "scenario=signed-out", settings: "page=settings&scenario=ready" })) {
      const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const page = await ctx.newPage();
      const cdp = await ctx.newCDPSession(page);
      await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
      if (cpu > 1) await cdp.send("Emulation.setCPUThrottlingRate", { rate: cpu });
      await page.addInitScript(() => {
        window.__lcp = 0;
        new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__lcp = e.startTime; }).observe({ type: "largest-contentful-paint", buffered: true });
      });
      await page.goto(`${BASE}/?${qs}`, { waitUntil: "networkidle" });
      await page.waitForTimeout(1500);
      const m = await page.evaluate(() => {
        const nav = performance.getEntriesByType("navigation")[0];
        const fcp = performance.getEntriesByName("first-contentful-paint")[0]?.startTime ?? 0;
        const by = {};
        for (const r of performance.getEntriesByType("resource")) {
          const t = /\.(webp|png|svg|jpg)/.test(r.name) ? "image" : /\.woff2/.test(r.name) ? "font" : /\.js/.test(r.name) ? "js" : /\.css/.test(r.name) ? "css" : /\.(webm|ogg)/.test(r.name) ? "media" : "other";
          by[t] = (by[t] ?? 0) + (r.encodedBodySize || r.transferSize || 0);
        }
        return { fcpMs: Math.round(fcp), lcpMs: Math.round(window.__lcp), domContentLoadedMs: Math.round(nav.domContentLoadedEventEnd), loadMs: Math.round(nav.loadEventEnd), bytesByType: by, totalKB: Math.round(Object.values(by).reduce((a, b) => a + b, 0) / 1024) };
      });
      out[`${name}@cpu${cpu}x`] = m;
      console.log(`${name} cpu×${cpu}: FCP ${m.fcpMs} ms · LCP ${m.lcpMs} ms · DCL ${m.domContentLoadedMs} ms · ${m.totalKB} KB`, JSON.stringify(Object.fromEntries(Object.entries(m.bytesByType).map(([k, v]) => [k, `${Math.round(v / 1024)}KB`]))));
      await ctx.close();
    }
  }
  await browser.close();
  writeFileSync(path.join(root, "screenshots", "perf-report.json"), JSON.stringify(out, null, 2));
} finally {
  server?.kill();
}
