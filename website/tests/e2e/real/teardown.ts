// Global teardown for API_TARGET=real: delete every BBWTEST* account and the synthetic rows, then show leftovers.
// KEEP_FIXTURES=1 keeps them for debugging (the next setup removes them anyway).
import { fixtures } from './wsl.ts';

export default async function teardown() {
  if (process.env.KEEP_FIXTURES === '1') return console.log('[real] KEEP_FIXTURES=1: BBWTEST fixtures kept');
  fixtures('cleanup');
  fixtures('check');
}
