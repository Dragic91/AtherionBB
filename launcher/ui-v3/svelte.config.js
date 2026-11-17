// Static SPA served from Tauri's asset protocol (no SSR, no Node server).
import adapter from "@sveltejs/adapter-static";
import { vitePreprocess } from "@sveltejs/vite-plugin-svelte";

/** @type {import('@sveltejs/kit').Config} */
const config = {
  preprocess: vitePreprocess(),
  kit: {
    adapter: adapter({ fallback: "index.html" }),
    // Strict CSP (LAUNCHER.md §6.2): SvelteKit emits hashes for its bootstrap; no other inline script.
    csp: {
      mode: "hash",
      directives: {
        "default-src": ["self"],
        "script-src": ["self"],
        "style-src": ["self"],
        // SvelteKit's own route announcer has one fixed inline style; allow exactly that hash.
        "style-src-attr": ["unsafe-hashes", "sha256-S8qMpvofolR8Mpjy4kQvEm7m1q8clzU4dfDH0AmvZjo="],
        // http://bbart.localhost = the shell's local client-art cache (D-032, src-tauri/src/art.rs)
        // blob: = textures three.js unpacks from a GLB; http://bbmodel.localhost = the shell's 3D armory models
        // (src-tauri/src/model.rs, built from the player's own client at run time, D-032)
        "img-src": ["self", "data:", "blob:", "http://bbart.localhost", "http://bbmodel.localhost"],
        "media-src": ["self", "http://bbart.localhost"],
        "font-src": ["self"],
        "connect-src": ["self", "ipc:", "http://ipc.localhost", "http://bbmodel.localhost", "blob:"],
      },
    },
    output: { bundleStrategy: "single" },
    // the shared engine bindings (launcher/engine-ts); `$engine/facade` is the UI surface
    alias: { $engine: "../engine-ts/src" },
  },
};

export default config;
