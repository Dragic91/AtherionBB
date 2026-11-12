// Pure helpers for scripts/postbuild.ts (and unit tests): T-DIST, CSP hashes, internal links, size budgets.
import { createHash } from 'node:crypto';

/** WEBSITE §1.4.1: a client file in dist/ fails the build. */
export const CLIENT_EXTENSIONS = ['.mpq', '.dbc', '.exe', '.dll', '.m2', '.blp', '.wmo', '.adt', '.wdt', '.map', '.vmtree', '.vmtile', '.mmap', '.mmtile'];

export function forbiddenFiles(paths: string[]): string[] {
  return paths.filter((p) => CLIENT_EXTENSIONS.some((ext) => p.toLowerCase().endsWith(ext)));
}

/**
 * D-032/D-033b: client-origin art must not reach a non-private build. Returns every file under a client-art folder and
 * every text file (html/css/js/json/xml/txt) that references /client-art/.
 */
export function clientArtLeaks(paths: string[], read: (p: string) => string): string[] {
  const out = paths.filter((p) => /(^|\/)client-art(\/|$)/i.test(p));
  for (const p of paths) if (/\.(html|css|js|mjs|json|xml|txt|caddy)$/i.test(p) && read(p).includes('/client-art/')) out.push(`${p} (reference)`);
  return out;
}

/** Inline <script> bodies (any type except JSON data blocks are executable; we hash all of them anyway). */
export function inlineScripts(html: string): string[] {
  const out: string[] = [];
  for (const m of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
    if (/\bsrc\s*=/.test(m[1])) continue;
    if (m[2].length === 0) continue;
    out.push(m[2]);
  }
  return out;
}

export function sha256Base64(text: string): string {
  return createHash('sha256').update(text, 'utf8').digest('base64');
}

/** Inline style="" attributes and <style> blocks — forbidden, because CSP style-src is 'self' only (§5.7). */
export function inlineStyles(html: string): string[] {
  const out: string[] = [];
  for (const m of html.matchAll(/<style\b[^>]*>([\s\S]*?)<\/style>/gi)) out.push(`<style>${m[1].slice(0, 60)}`);
  for (const m of html.matchAll(/<[a-z][^>]*\sstyle\s*=\s*("[^"]*"|'[^']*')/gi)) out.push(m[0].slice(0, 80));
  return out;
}

export function cspHeader(scriptHashes: string[]): string {
  const hashes = [...new Set(scriptHashes)].sort().map((h) => `'sha256-${h}'`).join(' ');
  return [
    "default-src 'self'",
    `script-src 'self'${hashes ? ' ' + hashes : ''}`,
    "style-src 'self'",
    // blob: = textures the shop's 3D viewer unpacks from a same-origin .glb (GLTFLoader, P20 redesign)
    "img-src 'self' data: blob:",
    "font-src 'self'",
    "connect-src 'self' blob:",
    "worker-src 'self' blob:",
    "frame-src 'none'",
    "frame-ancestors 'none'",
    "form-action 'self'",
    "base-uri 'none'",
    "object-src 'none'",
    'upgrade-insecure-requests',
  ].join('; ');
}

/** Internal href/src targets of a page (absolute-path links only; external links are checked by lychee in CI). */
export function internalLinks(html: string): string[] {
  const out = new Set<string>();
  for (const m of html.matchAll(/\s(?:href|src)\s*=\s*"(\/[^"#?]*)[^"]*"/gi)) if (!m[1].startsWith('//')) out.add(m[1]);
  return [...out];
}

/**
 * Does a link resolve inside dist? files = set of dist-relative paths ("index.html", "news/index.html", …).
 * rewrites mirrors the Caddy shells (§2.2): /armory/character/* → /armory/character/index.html, etc.
 */
export function resolves(link: string, files: Set<string>, rewrites: Array<[RegExp, string]> = SHELL_REWRITES): boolean {
  if (link.startsWith('/api/')) return true;
  for (const [re, target] of rewrites) if (re.test(link)) return files.has(target);
  const p = decodeURI(link).replace(/^\//, '');
  if (p === '') return files.has('index.html');
  if (files.has(p)) return true;
  if (p.endsWith('/')) return files.has(`${p}index.html`);
  return false;
}

export const SHELL_REWRITES: Array<[RegExp, string]> = [
  [/^\/armory\/character\/[^/]+\/?$/, 'armory/character/index.html'],
  [/^\/armory\/guild\/[^/]+\/?$/, 'armory/guild/index.html'],
];
