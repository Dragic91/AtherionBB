// Astro config — static output only (WEBSITE §5.1). Build flags come from the environment:
//   PUBLIC_MODE=1        build Register + Download (off until P17.6)
//   BB_BUILD=production|staging|dev   proof-gate behaviour (§4.3); default production
//   BB_THEME=w1|w2|w3    design theme (W1 Forge-lit Hall is the working default)
//   BB_OUT_DIR           output folder (default dist)
//   BB_SITE_URL          canonical origin (default from content/data/site.yaml)
import { defineConfig } from 'astro/config';
import svelte from '@astrojs/svelte';
import mdx from '@astrojs/mdx';
import { readFileSync } from 'node:fs';
import yaml from 'js-yaml';

const site = yaml.load(readFileSync(new URL('./content/data/site.yaml', import.meta.url), 'utf8'));
const apiTarget = process.env.BB_API_TARGET ?? 'http://127.0.0.1:8787';

export default defineConfig({
  site: process.env.BB_SITE_URL ?? site.siteUrl,
  output: 'static',
  outDir: process.env.BB_OUT_DIR ?? 'dist',
  trailingSlash: 'always',
  compressHTML: true,
  build: { format: 'directory', inlineStylesheets: 'never' },
  // No Shiki: it emits inline style attributes, which CSP style-src 'self' forbids.
  markdown: { syntaxHighlight: false },
  integrations: [svelte(), mdx()],
  i18n: { defaultLocale: 'en', locales: ['en'], routing: { prefixDefaultLocale: false } },
  devToolbar: { enabled: false },
  vite: {
    // Emit every script as a file (CSP script-src 'self'); only Astro island bootstraps stay inline (hashed).
    build: { assetsInlineLimit: 0 },
    server: {
      // Same-origin API in dev, like Caddy in prod: /api/* → bb-api (or the mock) with the prefix stripped.
      proxy: { '/api': { target: apiTarget, changeOrigin: false, rewrite: (p) => p.replace(/^\/api/, '') } },
    },
  },
});
