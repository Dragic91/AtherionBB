import { defineConfig } from "vite";
import { sveltekit } from "@sveltejs/kit/vite";

// Tauri expects a fixed dev port (ui v1 uses 1420; v2 uses 1421 so both can run side by side).
export default defineConfig({
  plugins: [sveltekit()],
  clearScreen: false,
  server: { port: 1421, strictPort: true, host: "127.0.0.1" },
  preview: { port: 4321, strictPort: true, host: "127.0.0.1" },
  build: { target: "es2022", assetsInlineLimit: 0 },
});
