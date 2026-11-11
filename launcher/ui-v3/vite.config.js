import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import { sveltekit } from "@sveltejs/kit/vite";

// Tauri expects a fixed dev port (ui v1 uses 1420; v2 uses 1421, v3 uses 1422 so all can run side by side).
// `--mode mock` (npm run dev / build:mock) swaps the real engine facade for the in-browser mock,
// for design review, screenshots and axe runs outside the app. Every other mode = real engine.
export default defineConfig(({ mode }) => ({
  plugins: [sveltekit()],
  clearScreen: false,
  resolve: {
    // engine-ts has its own node_modules; one copy of svelte + @tauri-apps/api in the bundle
    dedupe: ["svelte", "@tauri-apps/api"],
    alias:
      mode === "mock"
        ? [{ find: /^\.\/engine\/impl$/, replacement: fileURLToPath(new URL("./src/lib/engine/mock.ts", import.meta.url)) }]
        : [],
  },
  server: { port: 1422, strictPort: true, host: "127.0.0.1", fs: { allow: [".."] } },
  preview: { port: 4322, strictPort: true, host: "127.0.0.1" },
  build: { target: "es2022", assetsInlineLimit: 0 },
}));
