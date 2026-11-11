// `npm run mocks`: serve ui/ as plain static files so the mocks load the bundled fonts.
import { defineConfig } from "vite";
import { fileURLToPath } from "node:url";

export default defineConfig({
  root: fileURLToPath(new URL("..", import.meta.url)),
  configFile: false,
  server: { port: 1430, host: "127.0.0.1", open: "/mocks/index.html" },
});
