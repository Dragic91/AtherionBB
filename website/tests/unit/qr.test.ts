// QR encoder for the two-factor setup key (src/islands/qr.ts). Decoding was checked with an independent decoder
// (jsQR) for byte lengths 1–400 / versions 1–15; this guards the structure.
import { describe, expect, it } from 'vitest';
import { qrMatrix, qrPath } from '../../src/islands/qr.ts';

const uri = 'otpauth://totp/Atherion:ABCDEFGHIJKLMNOPQ?secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXPJBSWY3DP&issuer=Atherion&algorithm=SHA1&digits=6&period=30';

describe('qrMatrix', () => {
  it('picks the smallest version for level M byte mode', () => {
    expect(qrMatrix('A')).toHaveLength(21);
    expect(qrMatrix('x'.repeat(14))).toHaveLength(21);
    expect(qrMatrix('x'.repeat(15))).toHaveLength(25);
    expect(qrMatrix(uri)).toHaveLength(49); // version 8
  });
  it('draws finder, timing and dark-module patterns', () => {
    const m = qrMatrix(uri), n = m.length;
    const finder = (x0: number, y0: number) => {
      for (let y = 0; y < 7; y++) for (let x = 0; x < 7; x++) {
        const d = Math.max(Math.abs(x - 3), Math.abs(y - 3));
        expect(m[y0 + y][x0 + x]).toBe(d !== 2);
      }
    };
    finder(0, 0); finder(n - 7, 0); finder(0, n - 7);
    for (let i = 8; i < n - 8; i++) { expect(m[6][i]).toBe(i % 2 === 0); expect(m[i][6]).toBe(i % 2 === 0); }
    expect(m[n - 8][8]).toBe(true);
  });
  it('is deterministic and renders with a quiet zone', () => {
    expect(qrMatrix(uri)).toEqual(qrMatrix(uri));
    expect(qrPath([[true]])).toBe('M4 4h1v1h-1z');
  });
});
