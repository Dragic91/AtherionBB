// Checks the cinematic hero behaviour in a real browser (mock engine): the loop plays muted on Home and the game
// page, pauses when the page is hidden, and reduced motion shows the poster only (no <video> at all).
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
await browser.close();
process.exit(bad ? 1 : 0);
