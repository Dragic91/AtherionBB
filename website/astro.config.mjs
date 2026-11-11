// Astro config — static output only (WEBSITE §5.1). Build flags come from the environment:
//   PUBLIC_MODE=1        build Register + Download (off until P17.6)
//   BB_BUILD=production|staging|dev   proof-gate behaviour (§4.3); default production
//   PRIVATE_ART=1        include the gitignored public/client-art (real client art, D-032/D-033b); output dist-private/.
//                        Without it every build deletes <outDir>/client-art and postbuild asserts none is left.
//   BB_OUT_DIR           output folder (default dist, or dist-private with PRIVATE_ART=1)
//   BB_SITE_URL          canonical origin (default from content/data/site.yaml)
//   API_TARGET=real|mock|auto  (astro dev only) where /api/* is proxied: the real bb-api (API_URL, default
//                        http://127.0.0.1:8095), the mock (127.0.0.1:8787), or auto (default) = real when it answers
import { defineConfig } from 'astro/config';
import svelte from '@astrojs/svelte';
import mdx from '@astrojs/mdx';
import { readFileSync, rmSync } from 'node:fs';
import { assertArtAllowed, outDir, privateArt } from './scripts/out-dir.mjs';
import yaml from 'js-yaml';
import { MOCK_URL, resolveApiTarget } from './dev/api-target.mjs';

assertArtAllowed();

/** D-032: Astro copies public/ into the output; remove client art from every build that is not PRIVATE_ART. */
const stripClientArt = {
  name: 'bb-strip-client-art',
  hooks: {
    'astro:build:done': ({ dir }) => {
      if (!privateArt()) rmSync(new URL('client-art/', dir), { recursive: true, force: true });
    },
  },
};

const site = yaml.load(readFileSync(new URL('./content/data/site.yaml', import.meta.url), 'utf8'));
// Probe only for `astro dev` (the proxy); builds never talk to an API.
const apiTarget = process.argv.includes('dev') ? (await resolveApiTarget()).url : MOCK_URL;

export default defineConfig({
  site: process.env.BB_SITE_URL ?? site.siteUrl,
  output: 'static',
  outDir: outDir(),
  // 'always' for builds (Caddy serves directories); 'ignore' in astro dev so the /api proxy (no trailing slash) is reached.
  trailingSlash: process.argv.includes('dev') ? 'ignore' : 'always',
  compressHTML: true,
  build: { format: 'directory', inlineStylesheets: 'never' },
  // No Shiki: it emits inline style attributes, which CSP style-src 'self' forbids.
  markdown: { syntaxHighlight: false },
  integrations: [svelte(), mdx(), stripClientArt],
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
