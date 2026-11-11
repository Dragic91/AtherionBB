// ALTCHA-compatible proof-of-work solver (WEBSITE §5.8). Challenge from GET /v1/captcha/challenge:
// find n ≤ maxnumber with SHA-256(salt + n) = challenge; payload = base64(JSON{algorithm, challenge, number, salt, signature}).
export interface Challenge { algorithm: 'SHA-256'; challenge: string; salt: string; signature: string; maxnumber: number }

const hex = (buf: ArrayBuffer) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('');

export async function sha256Hex(text: string): Promise<string> {
  return hex(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text)));
}

export async function solve(c: Challenge, shouldStop: () => boolean = () => false): Promise<string | null> {
  if (c.algorithm !== 'SHA-256') return null;
  for (let n = 0; n <= c.maxnumber; n++) {
    if (n % 500 === 0) {
      if (shouldStop()) return null;
      await new Promise((r) => setTimeout(r, 0)); // keep the page responsive
    }
    if ((await sha256Hex(`${c.salt}${n}`)) === c.challenge) {
      return btoa(JSON.stringify({ algorithm: c.algorithm, challenge: c.challenge, number: n, salt: c.salt, signature: c.signature }));
    }
  }
  return null;
}
