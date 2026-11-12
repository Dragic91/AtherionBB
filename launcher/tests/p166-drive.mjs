// P16.6 app driver (installed/portable launcher over WebView2 CDP; start the app with
// WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=<port>). Uses ui-v3's Playwright install.
//   node launcher/tests/p166-drive.mjs <step> [args]      CDP=http://127.0.0.1:9333 by default
// Steps: state [shot] | offline | tab <label> | click <role> <name-regex> | text <sel> | eval <js> | shot <file>
//        | trace-settings (records every settings_save invoke with its JS stack, survives reloads) | trace-dump
//        | reload | wait-text <regex> [timeoutSec]
// Screenshots are the WebView's own pixels (the app window only).
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(path.join(here, "../ui-v3/package.json"));
const { chromium } = require("@playwright/test");

const CDP = process.env.CDP ?? "http://127.0.0.1:9333";
const [step, ...args] = process.argv.slice(2);
const browser = await chromium.connectOverCDP(CDP);
const ctx = browser.contexts()[0];
const page = ctx.pages().find((p) => p.url().startsWith("http://tauri.localhost")) ?? ctx.pages()[0];
page.setDefaultTimeout(30000);
const shot = async (file) => {
  await page.waitForTimeout(600);
  await page.screenshot({ path: file });
  console.log(`shot ${file}`);
};
const text = async (sel) => (await page.locator(sel).first().innerText()).replace(/\s+/g, " ").trim();
const TRACE = `(() => {
  const w = window;
  if (w.__bbTrace) return;
  w.__bbTrace = true;
  const keep = (e) => { try { const a = JSON.parse(sessionStorage.getItem('bbTrace') || '[]'); a.push(e); sessionStorage.setItem('bbTrace', JSON.stringify(a)); } catch {} };
  const hook = () => {
    const ti = w.__TAURI_INTERNALS__;
    if (!ti || ti.__bbHooked) return !!ti;
    const orig = ti.invoke.bind(ti);
    ti.invoke = (cmd, a, o) => {
      if (cmd === 'settings_save') keep({ t: new Date().toISOString(), cmd, args: a, stack: new Error().stack });
      return orig(cmd, a, o);
    };
    ti.__bbHooked = true;
    return true;
  };
  if (!hook()) { const iv = setInterval(() => { if (hook()) clearInterval(iv); }, 1); }
})();`;

try {
  switch (step) {
    case "state":
      console.log(`url ${page.url()} | welcome ${await page.locator(".welcome").count()} | shell ${await page.locator(".shell").count()}`);
      if (args[0]) await shot(args[0]);
      break;
    case "signin": {
      // credentials from the environment only (BBL_ACCOUNT / BBL_PW), never printed
      await page.locator("#acc").fill(process.env.BBL_ACCOUNT ?? "");
      await page.locator("#pw").fill(process.env.BBL_PW ?? "");
      await page.getByRole("button", { name: "Log In", exact: true }).click();
      await page.locator(".shell").waitFor();
      await page.waitForTimeout(2500);
      console.log("signed in");
      if (args[0]) await shot(args[0]);
      break;
    }
    case "fill":
      // fill <css selector> <value> [shot]
      await page.locator(args[0]).first().fill(args[1]);
      await page.locator(args[0]).first().dispatchEvent("change");
      await page.waitForTimeout(800);
      if (args[2]) await shot(args[2]);
      break;
    case "offline":
      await page.getByRole("button", { name: "Play offline" }).click();
      await page.locator(".shell").waitFor();
      await page.waitForTimeout(1500);
      console.log("shell shown (offline session)");
      break;
    case "tab":
      await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: new RegExp(`^${args[0]}`, "i") }).click();
      await page.waitForTimeout(1500);
      if (args[1]) await shot(args[1]);
      break;
    case "click":
      await page.getByRole(args[0], { name: new RegExp(args[1], "i") }).first().click();
      await page.waitForTimeout(1500);
      if (args[2]) await shot(args[2]);
      break;
    case "text":
      console.log(await text(args[0] ?? "body"));
      break;
    case "eval":
      console.log(JSON.stringify(await page.evaluate(args[0])));
      break;
    case "shot":
      await shot(args[0]);
      break;
    case "trace-settings":
      await ctx.addInitScript(TRACE);
      await page.evaluate(TRACE);
      console.log("tracing settings_save");
      break;
    case "trace-dump":
      console.log(await page.evaluate(() => sessionStorage.getItem("bbTrace") || "[]"));
      break;
    case "reload":
      await page.reload();
      await page.waitForTimeout(3000);
      console.log(`reloaded: ${page.url()}`);
      break;
    case "wait-text": {
      const re = new RegExp(args[0], "i");
      const until = Date.now() + Number(args[1] ?? 60) * 1000;
      for (;;) {
        const t = await page.locator("body").innerText();
        if (re.test(t)) { console.log(`found /${args[0]}/`); break; }
        if (Date.now() > until) throw new Error(`timeout waiting for /${args[0]}/`);
        await page.waitForTimeout(1000);
      }
      break;
    }
    default:
      throw new Error(`unknown step ${step}`);
  }
} finally {
  await browser.close();
}
