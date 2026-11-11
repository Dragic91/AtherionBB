// Drive the REAL launcher app (embedded ui-v3, real engine, real Tauri commands) through WebView2's DevTools
// protocol. Start the app with WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333, then:
//   node scripts/app-drive.mjs <step> [args]      (one step per call; the app keeps running between steps)
// Screenshots are the WebView's own pixels = the app window only. Credentials come from the environment
// (BBL_ACCOUNT / BBL_PW), never from arguments, and are never printed.
import { chromium } from "@playwright/test";

const CDP = process.env.CDP ?? "http://127.0.0.1:9333";
const [step, ...args] = process.argv.slice(2);
const browser = await chromium.connectOverCDP(CDP);
const page = browser.contexts()[0].pages().find((p) => p.url().startsWith("http://tauri.localhost")) ?? browser.contexts()[0].pages()[0];
page.setDefaultTimeout(30000);
const shot = async (file) => {
  await page.waitForTimeout(600);
  await page.screenshot({ path: file });
  console.log(`shot ${file}`);
};
const text = async (sel) => (await page.locator(sel).first().innerText()).replace(/\s+/g, " ").trim();
const go = async (label) => {
  await page.getByRole("navigation", { name: "Main" }).getByRole("button", { name: new RegExp(`^${label}`, "i") }).click();
  await page.waitForTimeout(800);
};
const log = [];
page.on("console", (m) => { if (m.type() === "error") log.push(`console.error: ${m.text()}`); });

try {
  switch (step) {
    case "state": {
      console.log(`url ${page.url()} | size ${JSON.stringify(page.viewportSize())}`);
      console.log(`welcome: ${await page.locator(".welcome").count()} | shell: ${await page.locator(".shell").count()}`);
      if (args[0]) await shot(args[0]);
      break;
    }
    case "signin": {
      await page.locator("#acc").fill(process.env.BBL_ACCOUNT ?? "");
      await page.locator("#pw").fill(process.env.BBL_PW ?? "");
      if (args[1]) await shot(args[1]); // filled form (password field is masked)
      await page.getByRole("button", { name: "Log In", exact: true }).click();
      await page.locator(".shell").waitFor();
      await page.waitForTimeout(2500);
      console.log(`signed in: ${await text(".social .name, .social .who")}`);
      if (args[0]) await shot(args[0]);
      break;
    }
    case "page": {
      // page <tab label | app page> <shot>
      const map = { home: "HOME", news: "NEWS", armory: "ARMORY", database: "DATABASE", game: "BRONZEBEARD" };
      if (map[args[0]]) await go(map[args[0]]);
      else await page.evaluate((p) => document.dispatchEvent(new CustomEvent("noop", { detail: p })), args[0]);
      await page.waitForTimeout(2500);
      console.log((await text("main")).slice(0, 900));
      if (args[1]) await shot(args[1]);
      break;
    }
    case "account": {
      await page.keyboard.press("Control+8");
      await page.waitForTimeout(2500);
      console.log((await text("main")).slice(0, 1200));
      if (args[0]) await shot(args[0]);
      break;
    }
    case "service": {
      // service <character name> <Rename|Re-customize|...> <shot>
      await page.keyboard.press("Control+8");
      await page.waitForTimeout(2500);
      await page.locator(".char, article, li", { hasText: args[0] }).getByRole("button", { name: "Services" }).first().click();
      await page.getByRole("button", { name: args[1], exact: true }).click();
      await page.waitForTimeout(2500);
      console.log(`toasts: ${await page.locator(".toast").allInnerTexts()}`);
      console.log((await text("main")).slice(0, 900));
      if (args[2]) await shot(args[2]);
      break;
    }
    case "stats": {
      await go("Bronzebeard");
      await page.getByRole("button", { name: "More", exact: true }).first().click();
      await page.getByRole("button", { name: "Stats" }).click();
      await page.waitForTimeout(3000);
      console.log((await text("main")).slice(0, 900));
      if (args[0]) await shot(args[0]);
      break;
    }
    case "search": {
      // search <armory|database> <query> <shot>
      await go(args[0] === "armory" ? "ARMORY" : "DATABASE");
      const box = page.locator("main input[type=search], main input.input").first();
      await box.fill(args[1]);
      await box.press("Enter");
      await page.waitForTimeout(3500);
      console.log((await text("main")).slice(0, 1200));
      if (args[2]) await shot(args[2]);
      break;
    }
    case "click": {
      // click <role> <name> [shot]
      await page.getByRole(args[0], { name: args[1] }).first().click();
      await page.waitForTimeout(2000);
      if (args[2]) await shot(args[2]);
      break;
    }
    case "text": {
      console.log(await text(args[0] ?? "body"));
      break;
    }
    case "signout": {
      await page.getByRole("button", { name: /app menu|Bronzebeard menu|menu/i }).first().click();
      await page.getByRole("button", { name: "Log out" }).click();
      await page.locator(".welcome").waitFor();
      await page.waitForTimeout(1200);
      console.log("signed out: welcome screen shown");
      if (args[0]) await shot(args[0]);
      break;
    }
    case "scrollshot": {
      // scrollshot <visible text> <shot>
      await page.getByText(args[0], { exact: false }).first().scrollIntoViewIfNeeded();
      await page.waitForTimeout(800);
      if (args[1]) await shot(args[1]);
      break;
    }
    case "eval": {
      console.log(JSON.stringify(await page.evaluate(args[0])));
      break;
    }
    default:
      throw new Error(`unknown step ${step}`);
  }
} finally {
  for (const l of log) console.log(l);
  await browser.close();
}
