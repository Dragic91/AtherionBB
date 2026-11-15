#!/usr/bin/env node
// Local stand-in for the production Caddy vhost (WEBSITE §7.2), for e2e tests and previews:
//  - serves a build folder (default dist/) with clean trailing-slash URLs and 301 from non-slash paths
//  - rewrites /armory/character/* and /armory/guild/* to their shells
//  - /api/* → the API, prefix stripped: --api <url> | mock | real; default API_TARGET (dev/api-target.mjs: the real
//    bb-api on 127.0.0.1:8095 when it answers, else the mock on 127.0.0.1:8787)
//  - 404.html with status 404; 503.html when the API is unreachable for /api/* calls is NOT used (API errors stay JSON)
//  - security headers incl. the CSP generated into <dist>/csp.caddy
// Usage: node dev/serve.mjs [--dir dist] [--port 4321] [--api http://127.0.0.1:8095|mock|real]
import { createServer, request } from 'node:http';
import { createReadStream, existsSync, readFileSync, statSync } from 'node:fs';
import { extname, join, normalize, resolve } from 'node:path';
import { resolveApiTarget } from './api-target.mjs';

const args = Object.fromEntries(process.argv.slice(2).reduce((a, v, i, arr) => (v.startsWith('--') ? [...a, [v.slice(2), arr[i + 1]]] : a), []));
const root = resolve(args.dir ?? 'dist');
const port = Number(args.port ?? 4321);
if (args.api === 'mock' || args.api === 'real') process.env.API_TARGET = args.api;
const api = new URL(/^https?:\/\//.test(args.api ?? '') ? args.api : (await resolveApiTarget({ quiet: true })).url);
const types = { '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.json': 'application/json; charset=utf-8', '.xml': 'application/xml; charset=utf-8', '.txt': 'text/plain; charset=utf-8', '.svg': 'image/svg+xml', '.woff2': 'font/woff2', '.png': 'image/png', '.webp': 'image/webp', '.avif': 'image/avif', '.ico': 'image/x-icon', '.jpg': 'image/jpeg', '.webmanifest': 'application/manifest+json', '.glb': 'model/gltf-binary', '.webm': 'video/webm', '.mp4': 'video/mp4' };

const cspFile = join(root, 'csp.caddy');
const csp = existsSync(cspFile) ? /Content-Security-Policy "([^"]+)"/.exec(readFileSync(cspFile, 'utf8'))?.[1] : null;
const security = {
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()',
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Resource-Policy': 'same-origin',
  ...(csp ? { 'Content-Security-Policy': csp.replace('; upgrade-insecure-requests', '') } : {}), // plain HTTP locally
};
const rewrites = [[/^\/armory\/character\/[^/]+\/$/, '/armory/character/index.html'], [/^\/armory\/guild\/[^/]+\/$/, '/armory/guild/index.html']];

function send(res, status, file, extra = {}) {
  const type = types[extname(file)] ?? 'application/octet-stream';
  const cache = /\/_astro\//.test(file) ? 'public, max-age=31536000, immutable' : 'max-age=0, must-revalidate';
  res.writeHead(status, { 'Content-Type': type, 'Cache-Control': cache, ...security, ...extra });
  createReadStream(file).on('error', () => res.destroy()).pipe(res);
}

createServer((req, res) => {
  res.on('error', () => {});
  const url = new URL(req.url, 'http://local');
  let path;
  try { path = decodeURIComponent(url.pathname); } catch { res.writeHead(400); return res.end(); }
  if (path.startsWith('/api/')) {
    const p = request({ host: api.hostname, port: api.port, method: req.method, path: url.pathname.slice(4) + url.search, headers: { ...req.headers, host: api.host } }, (r) => { res.writeHead(r.statusCode ?? 502, r.headers); r.pipe(res); });
    p.on('error', () => { if (res.headersSent) return res.destroy(); res.writeHead(503, { 'Content-Type': 'application/json' }); res.end('{"error":{"code":"unavailable","message":"API unreachable"}}'); });
    req.on('aborted', () => p.destroy());
    req.pipe(p);
    return;
  }
  if (path.includes('\0') || normalize(path).includes('..')) { res.writeHead(400); return res.end(); }
  for (const [re, target] of rewrites) if (re.test(path)) return send(res, 200, join(root, target));
  let file = join(root, path);
  if (existsSync(file) && statSync(file).isFile()) return send(res, 200, file);
  if (!path.endsWith('/') && !extname(path) && existsSync(join(root, path, 'index.html'))) { res.writeHead(301, { Location: `${path}/${url.search}` }); return res.end(); }
  if (!path.endsWith('/') && !extname(path) && rewrites.some(([re]) => re.test(`${path}/`))) { res.writeHead(301, { Location: `${path}/${url.search}` }); return res.end(); }
  file = join(root, path, 'index.html');
  if (existsSync(file)) return send(res, 200, file);
  return send(res, 404, join(root, '404.html'));
}).on('clientError', (e, sock) => sock.destroy()).listen(port, '127.0.0.1', () => console.log(`[serve] ${root} on http://127.0.0.1:${port} (api → ${api.origin})`));
process.on('uncaughtException', (e) => console.error('[serve] error (kept running):', e.message));
