import { defineConfig } from "vite";
import { sveltekit } from "@sveltejs/kit/vite";

// Tauri expects a fixed dev port; src-tauri is not watched.
export default defineConfig({
  plugins: [sveltekit()],
  resolve: { dedupe: ["svelte", "@tauri-apps/api"] },
  clearScreen: false,
  server: { port: 1420, strictPort: true, host: "127.0.0.1", watch: { ignored: ["**/src-tauri/**"] }, fs: { allow: [".."] } },
  build: { target: "es2022", assetsInlineLimit: 0 },
});
