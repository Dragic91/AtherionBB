// atherion:// deep links in the mock build (npm run build:mock && npm run deeplinktest).
// Cold start = ?deeplink=… (the shell's pending link); running window = the "deep-link" event (window.__bbMockEmit),
// including a second armory link while the Armory is already open. Exits 1 on the first failed check.
import { chromium } from "@playwright/test";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const BASE = process.env.BASE ?? "http://127.0.0.1:4322";
const Q = "scenario=ready&maintenance=0&freeze=1";

async function waitFor(url, ms = 20000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      if ((await fetch(url)).ok) return;
    } catch {}
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`server not up: ${url}`);
}

let server;
if (!process.env.BASE) server = spawn(process.execPath, [path.join(root, "node_modules/vite/bin/vite.js"), "preview"], { cwd: root, stdio: "ignore" });
let failed = 0;
const check = (ok, what) => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}`);
  if (!ok) failed++;
};
try {
  await waitFor(BASE);
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  const activeTab = () => page.locator("nav [aria-current='page'], nav .on, nav .active").first().innerText().catch(() => "");
  const sheetName = () => page.locator("article.sheet h2").innerText({ timeout: 5000 }).catch(() => "");
  const emit = (l) => page.evaluate((x) => window.__bbMockEmit("deep-link", x), l);

  await page.goto(`${BASE}/?deeplink=${encodeURIComponent("atherion://armory/brannoc")}&${Q}`, { waitUntil: "networkidle" });
  check((await sheetName()) === "Brannoc", "cold start armory link selects the character (name normalised)");
  check((await page.inputValue("#aq")) === "Brannoc", "armory search box holds the name");

  await emit({ kind: "armory", name: "Ysolde" });
  await page.waitForTimeout(900);
  check((await sheetName()) === "Ysolde", "running window: a second armory link while the Armory is open");

  await emit({ kind: "shop", sku: "mount-big-battle-bear" });
  await page.waitForTimeout(900);
  check(await page.getByText("Reins of the Big Battle Bear").first().isVisible(), "shop link opens the offer");

  await emit({ kind: "news", id: "n-restoration" });
  await page.waitForTimeout(700);
  check(/news/i.test(await activeTab()), `news link opens News (tab: ${await activeTab()})`);

  await emit({ kind: "play" });
  await page.waitForTimeout(700);
  check(/atherion/i.test(await activeTab()), `play link opens the game page (tab: ${await activeTab()})`);

  await page.goto(`${BASE}/?deeplink=${encodeURIComponent("atherion://armory/Ysolde1")}&page=home&${Q}`, { waitUntil: "networkidle" });
  await page.waitForTimeout(700);
  check(/home/i.test(await activeTab()), "invalid link is ignored (start page)");
  await browser.close();
} finally {
  server?.kill();
}
if (failed) {
  console.log(`DEEPLINK TEST: FAILED (${failed})`);
  process.exit(1);
}
console.log("DEEPLINK TEST: PASSED");
