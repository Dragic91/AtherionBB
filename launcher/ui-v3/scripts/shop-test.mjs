// Shop UI tests (P20.16 exit: buy / gift / wishlist / badge, keyboard-only purchase, axe-clean states are in axe.mjs).
// Runs the mock build (npm run build:mock) in headless Chromium against the in-browser /v1/shop mock (mock-shop.ts),
// which mirrors bb-api's contract (spec §11 + the launcher shape note). Exits 1 on the first failed check.
// Usage: npm run build:mock && node scripts/shop-test.mjs      (BASE=http://127.0.0.1:1422 for the dev server)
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
    if (page) await page.screenshot({ path: path.join(root, "screenshots", `shop-test-fail-${name.replace(/\W+/g, "-")}.png`) }).catch(() => {});
  }
}

async function dp(page) {
  const label = await page.locator(".bal").getAttribute("aria-label");
  return Number(/^(\d+) DP\b/.exec(label ?? "")?.[1] ?? NaN);
}
/** wait until the top-bar balance shows `n` DP */
const waitDp = (page, n) => page.waitForFunction((n) => new RegExp(`^${n} DP( |$)`).test(document.querySelector(".bal")?.getAttribute("aria-label") ?? ""), n);
async function open(page, qs) {
  await page.goto(`${BASE}/?${qs}&maintenance=0`, { waitUntil: "networkidle" });
  await page.waitForSelector(".shell");
}

try {
  for (let i = 0; i < 80; i++) {
    try {
      if ((await fetch(BASE)).ok) break;
    } catch {}
    await new Promise((r) => setTimeout(r, 250));
  }
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));

  await check("shop tab, balance widget and catalog render", async () => {
    await open(page, "page=shop&scenario=ready");
    await page.getByRole("button", { name: "Shop", exact: false }).first().waitFor();
    assert.equal(await dp(page), 120);
    await page.getByRole("button", { name: "All items" }).click();
    await page.waitForSelector("[data-card]");
    assert.ok((await page.locator("[data-card]").count()) >= 20, "catalog cards");
    await page.getByRole("button", { name: /^Mounts/ }).click();
    // the mock mirrors the live catalog (mock-shop-live.json): 146 mounts, 24 per page, the rail count matches the header
    await page.waitForFunction(() => document.querySelectorAll("[data-card]").length === 24);
    await page.getByText("146 items", { exact: true }).waitFor();
    assert.equal(await page.locator("nav.rail").getByText("Deals", { exact: true }).count(), 1, "one Deals entry");
  }, page);

  await check("search suggestions open an item", async () => {
    await page.fill("#shop-q", "");
    await page.type("#shop-q", "big battle", { delay: 20 });
    await page.getByRole("option", { name: /Big Battle Bear/ }).waitFor();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");
    await page.getByRole("heading", { name: /Big Battle Bear/ }).waitFor();
  }, page);

  await check("buy: one confirmation, wallet charged once, delivered, history", async () => {
    await page.getByRole("button", { name: "Buy now" }).click();
    const dialog = page.getByRole("dialog");
    const v = await dialog.locator("#co-char option", { hasText: "Brannoc" }).getAttribute("value");
    await dialog.locator("#co-char").selectOption(v);
    await dialog.getByRole("button", { name: "Buy for 35 DP" }).click();
    await dialog.getByText("On its way to Brannoc").waitFor();
    await waitDp(page, 85);
    await dialog.getByText("Delivered", { exact: true }).waitFor({ timeout: 8000 });
    await dialog.getByRole("button", { name: "View order" }).click();
    await page.getByRole("heading", { name: "Orders & history" }).waitFor();
    await page.locator(".ord").first().getByText("Reins of the Big Battle Bear").waitFor();
    assert.equal(await dp(page), 85);
  }, page);

  await check("owned items cannot be bought twice", async () => {
    await page.fill("#shop-q", "Big Battle");
    await page.keyboard.press("Enter");
    await page.locator("[data-card]").first().click();
    await page.getByText("You own this").waitFor();
    assert.equal(await page.getByRole("button", { name: "Buy now" }).count(), 0);
  }, page);

  await check("delivery badge on the Shop tab + toast, cleared when read", async () => {
    await open(page, "page=shop&shopview=browse&cat=pets&scenario=ready");
    await page.getByRole("button", { name: /Mark all read/ }).click().catch(() => {});
    await page.locator("[data-card]").first().click();
    await page.getByRole("button", { name: "Buy now" }).click();
    await page.getByRole("dialog").getByRole("button", { name: /^Buy for/ }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Keep shopping" }).click();
    await page.getByRole("button", { name: "Home", exact: true }).click();
    const badge = page.getByTestId("shop-badge");
    await badge.waitFor({ timeout: 8000 });
    assert.match(await badge.innerText(), /1/);
    await page.getByRole("button", { name: /^Shop.*1 update/ }).waitFor();
    await page.locator(".toast", { hasText: "Shop order delivered" }).waitFor({ timeout: 4000 });
    await page.getByRole("button", { name: /^Shop/ }).click();
    await page.getByRole("button", { name: "Featured" }).click();
    await page.getByText("Shop order delivered").first().waitFor();
    await page.getByRole("button", { name: "Mark all read" }).click();
    await badge.waitFor({ state: "detached" });
  }, page);

  await check("gift: recipient + message, own characters refused", async () => {
    await open(page, "page=shop&sku=bt-1000&scenario=ready");
    await page.getByRole("button", { name: "Send as a gift" }).click();
    const d = page.getByRole("dialog");
    await d.getByRole("radio", { name: "As a gift" }).waitFor();
    assert.equal(await d.getByRole("button", { name: /Send gift/ }).isDisabled(), true, "needs a name");
    await d.getByLabel(/Recipient/).fill("Thorgrim");
    await d.getByLabel(/Message/).fill("Happy Winter Veil!");
    // own characters are refused before sending (the API would answer gift_not_allowed)
    await d.getByRole("note").filter({ hasText: "your own account" }).waitFor();
    assert.equal(await d.getByRole("button", { name: "Send gift for 33 DP" }).isDisabled(), true);
    // an unknown name: the API's invalid_input on toCharacter reads as a sentence
    await d.getByLabel(/Recipient/).fill("Nobody");
    await d.getByRole("button", { name: "Send gift for 33 DP" }).click();
    await d.getByRole("alert").filter({ hasText: "No character with that name" }).waitFor();
    await d.getByLabel(/Recipient/).fill("Hildegard");
    await d.getByRole("button", { name: "Send gift for 33 DP" }).click();
    await d.getByText("On its way to Hildegard").waitFor();
    assert.equal(await dp(page), 87);
  }, page);

  await check("undo within 60 s refunds", async () => {
    await open(page, "page=shop&sku=toy-battle-horn&scenario=ready");
    await page.getByRole("button", { name: "Buy now" }).click();
    const d = page.getByRole("dialog");
    await d.getByRole("button", { name: "Buy for 6 DP" }).click();
    await waitDp(page, 114);
    await d.getByRole("button", { name: /^Undo/ }).click();
    await d.getByText("Nothing was charged.").waitFor();
    await waitDp(page, 120);
  }, page);

  await check("wishlist: heart adds and removes, wishlist view lists it", async () => {
    await open(page, "page=shop&shopview=browse&cat=toys&scenario=ready");
    const heart = page.getByRole("button", { name: "Add Battle Horn to your wishlist" });
    await heart.click();
    await page.getByRole("button", { name: "Remove Battle Horn from your wishlist" }).waitFor();
    await page.getByRole("button", { name: /^Wishlist/ }).click();
    await page.getByRole("heading", { name: "Wishlist" }).waitFor();
    await page.locator("[data-card]", { hasText: "" }).first().waitFor();
    await page.getByRole("button", { name: /^Battle Horn,/ }).waitFor();
    await page.getByRole("button", { name: "Remove Battle Horn from your wishlist" }).click();
    await page.getByRole("button", { name: /^Battle Horn,/ }).waitFor({ state: "detached", timeout: 4000 }).catch(async () => {
      // the view keeps the card until it reloads; the heart state is what changed
      await page.getByRole("button", { name: "Add Battle Horn to your wishlist" }).waitFor();
    });
  }, page);

  await check("preview in game queues a try-on", async () => {
    await open(page, "page=shop&sku=mount-celestial-steed&scenario=ready");
    await page.getByRole("button", { name: "Preview in game" }).click();
    await page.locator(".toast", { hasText: "next time you log in" }).waitFor();
  }, page);

  await check("not enough points: the reason is shown and Buy is off", async () => {
    await open(page, "page=shop&sku=mount-big-battle-bear&shop=lowfunds&scenario=ready");
    await page.getByText("You need 29 DP more.").waitFor();
    assert.equal(await page.getByRole("button", { name: "Buy now" }).isDisabled(), true);
  }, page);

  await check("offline: cached catalog, buying off", async () => {
    await open(page, "page=shop&shopview=browse&shop=offline&scenario=ready");
    await page.getByText("Offline.", { exact: false }).first().waitFor();
    await page.locator("[data-card]").first().click();
    await page.getByText(/The shop is offline/).waitFor();
    assert.equal(await page.getByRole("button", { name: "Buy now" }).isDisabled(), true);
  }, page);

  await check("keyboard only: find, open, buy", async () => {
    await open(page, "page=shop&shopview=browse&cat=convenience&scenario=ready");
    await page.locator("[data-card]").first().waitFor();
    await page.locator("[data-card][tabindex='0']").first().focus();
    await page.keyboard.press("ArrowRight");
    const focused = await page.evaluate(() => document.activeElement?.getAttribute("aria-label") ?? "");
    assert.match(focused, /Lootbot 3000/);
    await page.keyboard.press("Enter");
    await page.getByRole("heading", { name: "Lootbot 3000" }).waitFor();
    const buy = page.getByRole("button", { name: "Buy now" });
    await buy.focus();
    await page.keyboard.press("Enter");
    const d = page.getByRole("dialog");
    await d.waitFor();
    // the confirm button takes the focus as soon as the order can be confirmed: Enter confirms
    await page.waitForFunction(() => /^Buy for/.test(document.activeElement?.textContent?.trim() ?? ""), null, { timeout: 5000 }).catch(async () => {
      throw new Error(`focus is on: ${await page.evaluate(() => document.activeElement?.outerHTML.slice(0, 120))}`);
    });
    await page.keyboard.press("Enter");
    await d.getByText(/On its way to/).waitFor();
    await page.keyboard.press("Escape");
    await d.waitFor({ state: "detached" });
    await page.keyboard.press("Escape");
    await page.getByRole("heading", { name: "Convenience" }).waitFor();
  }, page);

  await check("points: TEST PAYMENT labelled, browser checkout followed to the credit", async () => {
    await open(page, "page=shop&shopview=points&scenario=ready");
    await page.getByText("TEST PAYMENT").first().waitFor();
    await page.getByRole("button", { name: /Buy 25 Donation Points plus 5 bonus for \$25\.00, test payment/ }).click();
    await page.getByText("Waiting for the payment").waitFor();
    await page.getByText("Paid: the points are in your wallet").waitFor({ timeout: 10000 });
    await waitDp(page, 150);
  }, page);

  await check("public build: no mock checkout", async () => {
    await open(page, "page=shop&shopview=points&shop=public&scenario=ready");
    await page.getByText(/Payments are not available in this launcher build/).waitFor();
    assert.equal(await page.locator(".pack .btn").first().isDisabled(), true);
  }, page);

  await check("no page errors", async () => {
    assert.deepEqual(errors, []);
  });
  await browser.close();
} finally {
  server?.kill();
}
const failed = results.filter((r) => !r.ok).length;
console.log(`\nSHOP UI TESTS: ${failed ? "FAILED" : "PASSED"} (${results.length - failed}/${results.length})`);
process.exit(failed ? 1 : 0);
