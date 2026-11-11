// Runs tests/e2e/real/fixtures.sh where MySQL lives: through wsl.exe on Windows, directly with bash elsewhere.
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const script = fileURLToPath(new URL('./fixtures.sh', import.meta.url));
const toWsl = (p: string) => p.replace(/^([A-Za-z]):[\\/]/, (_, d: string) => `/mnt/${d.toLowerCase()}/`).replace(/\\/g, '/');

export function fixtures(cmd: 'seed' | 'cleanup' | 'check') {
  const win = process.platform === 'win32';
  const r = spawnSync(win ? 'wsl.exe' : 'bash', win ? ['-e', 'bash', toWsl(script), cmd] : [script, cmd], { encoding: 'utf8', input: '', timeout: 120_000 });
  const out = `${r.stdout ?? ''}${r.stderr ?? ''}`.replace(/\r/g, '').trim();
  if (out) console.log(out.split('\n').map((l) => `[fixtures] ${l}`).join('\n'));
  if (r.status !== 0) throw new Error(`fixtures.sh ${cmd} failed (exit ${r.status ?? r.error?.message})`);
}
