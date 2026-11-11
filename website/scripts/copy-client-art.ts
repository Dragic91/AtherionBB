// Fill the gitignored public/client-art/ (D-032/D-033b) from the launcher's already extracted client art
// (launcher/ui-v3/static/client-art, made by launcher/tools/extract-client-art.py from the owner's own client).
// Usage: npm run art [-- <source dir>]. To extract straight from the client instead:
//   python -I launcher/tools/extract-client-art.py --client <client> --mpqcli <mpqcli> --list launcher/tools/client-art.list --out website/public/client-art
import { copyFileSync, existsSync, mkdirSync, readdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const site = join(dirname(fileURLToPath(import.meta.url)), '..');
const src = resolve(process.argv[2] ?? join(site, '../launcher/ui-v3/static/client-art'));
const out = join(site, 'public/client-art');
if (!existsSync(join(src, 'manifest.json'))) {
  console.error(`[art] no extracted client art in ${src} (run launcher/tools/extract-client-art.py first)`);
  process.exit(1);
}
mkdirSync(out, { recursive: true });
const files = readdirSync(src).filter((f) => /\.(webp|json)$/.test(f));
for (const f of files) copyFileSync(join(src, f), join(out, f));
console.log(`[art] copied ${files.length} client-art files to public/client-art/ (gitignored; only dev and PRIVATE_ART=1 builds use them)`);
