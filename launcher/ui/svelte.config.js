// Static SPA served from Tauri's asset protocol (no SSR, no Node server).
import adapter from "@sveltejs/adapter-static";
import { vitePreprocess } from "@sveltejs/vite-plugin-svelte";

/** @type {import('@sveltejs/kit').Config} */
const config = {
  preprocess: vitePreprocess(),
  kit: {
    adapter: adapter({ fallback: "index.html" }),
    // Never inline scripts into index.html beyond SvelteKit's bootstrap (strict CSP, §6.2).
    output: { bundleStrategy: "single" },
    // shared engine bindings (launcher/engine-ts)
    alias: { $engine: "../engine-ts/src" },
  },
};

export default config;
