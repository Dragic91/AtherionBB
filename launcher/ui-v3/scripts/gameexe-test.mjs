// D-042 Settings → Game & launch: per-profile game executable switch (Follow release / Ascension.exe / Atherion.exe),
// the "Play starts …" preview and the saved settings value. Runs the mock build (npm run build:mock) in headless
// Chromium. Exits 1 on the first failed check.
// Usage: npm run build:mock && node scripts/gameexe-test.mjs      (BASE=http://127.0.0.1:1422 for the dev server)
import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";
import assert from "node:assert/strict";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const BASE = process.env.BASE ?? "http://127.0.0.1:4322";
let server;
if (!process.env.BASE) server = spawn(process.execPath, [path.join(root, "node_modules/vite/bin/vite.js"), "preview"], { cwd: root, stdio: "ignore" });

const results = [];
async function check(name, fn, page) {
  const t = Date.now();
  try {
    await fn();
    results.push({ name, ok: true });
    console.log(`PASS  ${name} (${Date.now() - t} ms)`);
  } catch (e) {
    results.push({ name, ok: false });
    console.log(`FAIL  ${name}\n      ${String(e?.message ?? e).split("\n").slice(0, 6).join("\n      ")}`);
    if (page) await page.screenshot({ path: path.join(root, "screenshots", `gameexe-test-fail-${name.replace(/\W+/g, "-")}.png`) }).catch(() => {});
  }
}

async function openGame(page, extra = "") {
  await page.goto(`${BASE}/?page=settings&scenario=ready&maintenance=0${extra}`, { waitUntil: "networkidle" });
  await page.waitForSelector(".shell");
  await page.getByRole("button", { name: "Game & launch" }).click();
  await page.locator("#gexe-pristine").waitFor();
}
const starts = (page, p) => page.locator(`[data-gexe-starts="${p}"]`).innerText();

try {
  for (let i = 0; i < 80; i++) {
    try {
      if ((await fetch(BASE)).ok) break;
    } catch {}
    await new Promise((r) => setTimeout(r, 250));
  }
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ viewport: { width: 1280, height: 800 } })).newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));

  await check("default: follow release, Play starts Ascension.exe, three labelled options", async () => {
    await openGame(page);
    for (const p of ["pristine", "hd"]) {
      const sel = page.locator(`#gexe-${p}`);
      assert.equal(await sel.inputValue(), "release", p);
      assert.equal((await starts(page, p)).trim(), "Play starts Ascension.exe (32-bit)", p);
    }
    const opts = await page.locator("#gexe-pristine option").allInnerTexts();
    assert.deepEqual(opts, ["Follow release (default)", "Ascension.exe (32-bit)", "Atherion.exe (64-bit)"]);
    // the select is labelled by its row (accessible name)
    assert.ok(await page.getByLabel("Game executable (Standard)").count(), "label for #gexe-pristine");
  }, page);

  await check("choosing Atherion.exe previews it before saving and marks the page dirty", async () => {
    await page.locator("#gexe-pristine").selectOption("Atherion.exe");
    assert.equal((await starts(page, "pristine")).trim(), "Play starts Atherion.exe (64-bit)");
    assert.equal((await starts(page, "hd")).trim(), "Play starts Ascension.exe (32-bit)", "other profile unchanged");
    assert.equal(await page.getByRole("button", { name: "Save changes" }).isEnabled(), true);
  }, page);

  await check("save persists profiles.pristine.gameExe and it survives leaving the page", async () => {
    await page.getByRole("button", { name: "Save changes" }).click();
    await page.getByText("Settings saved").first().waitFor();
    await page.getByRole("button", { name: "Home" }).first().click();
    // the brand menu (title bar) → Settings: a fresh page whose draft comes from the saved settings
    await page.getByRole("button", { name: /Atherion Warcraft Reborn/ }).first().click();
    await page.getByRole("button", { name: "Settings", exact: true }).click();
    await page.getByRole("button", { name: "Game & launch" }).click();
    assert.equal(await page.locator("#gexe-pristine").inputValue(), "Atherion.exe");
    assert.equal((await starts(page, "pristine")).trim(), "Play starts Atherion.exe (64-bit)");
  }, page);

  await check("follow release takes the installed release's exe (release asks for Atherion.exe)", async () => {
    await openGame(page, "&releaseExe=Atherion.exe");
    assert.equal(await page.locator("#gexe-hd").inputValue(), "release");
    assert.equal((await starts(page, "hd")).trim(), "Play starts Atherion.exe (64-bit)");
    // forcing the 32-bit client overrides the release
    await page.locator("#gexe-hd").selectOption("Ascension.exe");
    assert.equal((await starts(page, "hd")).trim(), "Play starts Ascension.exe (32-bit)");
    await page.locator("#gexe-hd").selectOption("release");
    assert.equal((await starts(page, "hd")).trim(), "Play starts Atherion.exe (64-bit)");
  }, page);

  await check("no page errors", async () => assert.deepEqual(errors, []), page);
  await browser.close();
} finally {
  server?.kill();
}
const failed = results.filter((r) => !r.ok).length;
console.log(`\ngameexe-test: ${results.length - failed}/${results.length} passed`);
process.exit(failed ? 1 : 0);
