// T-DIST (WEBSITE §1.4.1): fail when a build folder contains a client file. Usage: node scripts/check-dist.ts [dir]
import { readdirSync, statSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { forbiddenFiles } from '../src/lib/build-checks.ts';

const dir = resolve(process.argv[2] ?? 'dist');
const walk = (d: string): string[] => readdirSync(d).flatMap((f) => (statSync(join(d, f)).isDirectory() ? walk(join(d, f)) : [join(d, f)]));
const bad = forbiddenFiles(walk(dir).map((f) => relative(dir, f).replace(/\\/g, '/')));
if (bad.length) {
  console.error(`[check-dist] FAIL: client files in ${dir}: ${bad.join(', ')}`);
  process.exit(1);
}
console.log(`[check-dist] OK: no client files in ${dir}`);
