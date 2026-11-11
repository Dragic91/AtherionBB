// Cross-platform "VAR=x cmd": node scripts/run-env.ts A=1 B=2 -- npm run build
import { spawnSync } from 'node:child_process';

const args = process.argv.slice(2);
const sep = args.indexOf('--');
if (sep < 0) throw new Error('usage: run-env.ts VAR=value ... -- command args');
const env = { ...process.env };
for (const kv of args.slice(0, sep)) {
  const i = kv.indexOf('=');
  env[kv.slice(0, i)] = kv.slice(i + 1);
}
const [cmd, ...rest] = args.slice(sep + 1);
const r = spawnSync(cmd, rest, { stdio: 'inherit', env, shell: process.platform === 'win32' });
process.exit(r.status ?? 1);
