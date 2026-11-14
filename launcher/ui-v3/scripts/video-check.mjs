// Checks the cinematic hero behaviour in a real browser (mock engine): the loop plays muted on Home and the game
// page, pauses when the page is hidden, and reduced motion shows the poster only (no <video> at all).
// Recovery (audit L5): a loop whose file failed comes back without navigation when the art layer reports ready,
// when the window becomes visible again, and on its own backoff (4 s).
// Usage: BASE=http://127.0.0.1:1422 node scripts/video-check.mjs
import { chromium } from "@playwright/test";

const BASE = process.env.BASE ?? "http://127.0.0.1:1422";
const browser = await chromium.launch();
let bad = 0;
const ok = (c, m) => { console.log(`${c ? "PASS" : "FAIL"}  ${m}`); if (!c) bad++; };
const state = (p) => p.evaluate(() => [...document.querySelectorAll("video")].map((v) => ({ src: v.currentSrc.split("/").pop(), t: +v.currentTime.toFixed(2), paused: v.paused, muted: v.muted, shown: getComputedStyle(v).opacity })));

for (const page of ["home", "game"]) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const p = await ctx.newPage();
  await p.goto(`${BASE}/?page=${page}&scenario=ready&maintenance=0`, { waitUntil: "networkidle" });
  await p.waitForTimeout(3500);
  const s = await state(p);
  ok(s.length === 1 && !s[0].paused && s[0].t > 0.5 && s[0].muted && s[0].shown === "1", `${page}: loop plays muted and is faded in ${JSON.stringify(s)}`);
  // hide the page (what WebView2 reports when the window is minimised / sent to the tray), then show it again
  const setVis = (v) => p.evaluate((v) => { Object.defineProperty(document, "visibilityState", { configurable: true, get: () => v }); document.dispatchEvent(new Event("visibilitychange")); }, v);
  await setVis("hidden");
  await p.waitForTimeout(600);
  const s2 = await state(p);
  ok(s2[0]?.paused === true, `${page}: paused while hidden ${JSON.stringify(s2)}`);
  await setVis("visible");
  await p.waitForTimeout(800);
  const s3 = await state(p);
  ok(s3[0]?.paused === false, `${page}: resumes when visible again ${JSON.stringify(s3)}`);
  await ctx.close();
}
{
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 }, reducedMotion: "reduce" });
  const p = await ctx.newPage();
  await p.goto(`${BASE}/?page=home&scenario=ready&maintenance=0`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1500);
  const s = await state(p);
  const poster = await p.evaluate(() => { const i = document.querySelector(".hv .poster"); return i ? { src: i.currentSrc.split("/").pop(), w: i.naturalWidth } : null; });
  ok(s.length === 0 && poster?.w > 0, `reduced motion: poster only ${JSON.stringify({ videos: s.length, poster })}`);
  await ctx.close();
}
// ---- L5 recovery: the game page's fixed Ironforge loop fails first (file not there yet), then the file appears
const LOOP = "hero-dunmorogh-ironforge.webm";
const brokenThenRecovered = async (name, trigger, within) => {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const p = await ctx.newPage();
  let block = true;
  await p.route(`**/${LOOP}*`, (r) => (block ? r.fulfill({ status: 404, body: "" }) : r.continue()));
  await p.goto(`${BASE}/?page=game&scenario=ready&maintenance=0`, { waitUntil: "networkidle" });
  await p.waitForTimeout(1200);
  const s0 = await state(p);
  ok(s0.length === 0, `${name}: failed loop falls back to the poster ${JSON.stringify(s0)}`);
  block = false; // the launcher-art layer is installed now
  const t0 = Date.now();
  await trigger(p);
  let s = [];
  while (Date.now() - t0 < within) {
    await p.waitForTimeout(250);
    s = await state(p);
    if (s.length === 1 && !s[0].paused && s[0].t > 0.3 && s[0].shown === "1") break;
  }
  const ms = Date.now() - t0;
  const epoch = await p.evaluate(() => document.querySelector(".hv video")?.dataset.epoch ?? null);
  ok(s.length === 1 && !s[0].paused && s[0].t > 0.3 && s[0].shown === "1" && Number(epoch) >= 1, `${name}: loop recovers on the same page in ${ms} ms (epoch ${epoch}) ${JSON.stringify(s)}`);
  await ctx.close();
  return ms;
};
// 1. the art layer reports ready (engine event "client-art"; mock builds expose the emitter)
const tArt = await brokenThenRecovered("art-ready event", (p) => p.evaluate(() => window.__bbMockEmit("client-art", { ready: true, running: false, files: 10, done: 10, total: 10, error: null, source: "launcher-art", baseUrl: "/client-art/" })), 2500);
ok(tArt < 2500, `art-ready recovery is immediate, not the 4 s backoff (${tArt} ms)`);
// 2. the window becomes visible again (minimised / tray -> restored)
const tVis = await brokenThenRecovered("visible again", (p) => p.evaluate(() => { Object.defineProperty(document, "visibilityState", { configurable: true, get: () => "visible" }); document.dispatchEvent(new Event("visibilitychange")); }), 2500);
ok(tVis < 2500, `visibility recovery is immediate (${tVis} ms)`);
// 3. no event at all: the backoff retries on its own
await brokenThenRecovered("backoff, no event", async () => {}, 9000);

await browser.close();
process.exit(bad ? 1 : 0);
