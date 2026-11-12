// Local review server for the viewer prototype: http://127.0.0.1:<port>/page/viewer.html (binds to localhost only;
// serves client-origin renders, so never expose it). node serve-viewer.mjs [--port 4377]
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { args } from './lib/common.mjs';

const o = args();
const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOTS = { '/three/': path.join(HERE, 'node_modules', 'three'), '/viewer/': path.resolve(HERE, '..', '..', 'website', 'src', 'lib', 'shop-viewer'),
  '/page/': path.join(HERE, 'page'), '/renders/': o.out };
const MIME = { '.js': 'text/javascript', '.html': 'text/html; charset=utf-8', '.glb': 'model/gltf-binary', '.webp': 'image/webp', '.json': 'application/json', '.png': 'image/png' };
const port = Number(o.port || 4377);
http.createServer((req, res) => {
  const u = decodeURIComponent(new URL(req.url, 'http://x').pathname);
  const pre = Object.keys(ROOTS).find((p) => u.startsWith(p));
  const file = pre && path.resolve(ROOTS[pre], '.' + u.slice(pre.length - 1));
  if (!file || !file.startsWith(path.resolve(ROOTS[pre])) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) { res.writeHead(404); return res.end('not found'); }
  res.writeHead(200, { 'content-type': MIME[path.extname(file)] || 'application/octet-stream', 'cache-control': 'no-store' });
  fs.createReadStream(file).pipe(res);
}).listen(port, '127.0.0.1', () => console.log(`viewer: http://127.0.0.1:${port}/page/viewer.html`));
